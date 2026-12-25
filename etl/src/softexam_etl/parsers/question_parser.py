"""Parser for Yuque `章节真题.pdf` supporting single-choice, multi-blank, and 2x2 formula grids."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from softexam_etl.parsers.note_parser import ChapterNoteMetadata
from softexam_etl.parsers.pdf_blocks import PageElement, extract_pdf_elements, save_image_as_webp
from softexam_etl.schemas import Question, SubQuestion, TopicSummary
from softexam_etl.uid import compute_stem_hash, generate_question_uid, normalize_option


_BLANK_HEADER_RE = re.compile(r"^[（(]\s*(\d{1,3})\s*[）)]\s*(.*)$")
_SESSION_RE = re.compile(
    r"[（(]\s*((?:19|20)\d{2})\s*年?\s*([上下]半年)?\s*[）)]"
)
_INLINE_BLANK_REF_RE = re.compile(r"[（(]\s*(\d{1,3})\s*[）)]")
_OPTION_START_RE = re.compile(r"^([A-D])\s*[.、．:：]\s*(.*)$")
_GRID_AB_RE = re.compile(r"^A(?:\s+B)?$")
_GRID_CD_RE = re.compile(r"^C(?:\s+D)?$")
_SQL_LINE_RE = re.compile(
    r"^\s*(SELECT|CREATE\s+TABLE|CREATE\s+VIEW|CREATE\s+INDEX|GRANT|REVOKE|INSERT\s+INTO|UPDATE\s+|DELETE\s+FROM|ALTER\s+TABLE|FROM\s+|WHERE\s+|GROUP\s+BY|ORDER\s+BY|HAVING\s+)",
    re.IGNORECASE,
)


@dataclass
class _SubDraft:
    label: str
    options_map: dict[str, str] = field(default_factory=dict)
    option_order: list[str] = field(default_factory=list)
    option_image_elements: list[PageElement] = field(default_factory=list)
    grid_header_seen: bool = False

    @property
    def last_letter(self) -> str | None:
        return self.option_order[-1] if self.option_order else None

    @property
    def has_d(self) -> bool:
        return "D" in self.options_map

    @property
    def has_any_options(self) -> bool:
        return bool(self.options_map) or bool(self.option_image_elements)

    def add_option_text(self, letter: str, text: str) -> None:
        letter = letter.upper()
        cleaned = text.strip()
        if letter not in self.options_map:
            self.option_order.append(letter)
            self.options_map[letter] = cleaned
        elif cleaned:
            self.options_map[letter] = f"{self.options_map[letter]} {cleaned}".strip()

    def append_to_last_option(self, text: str) -> None:
        if not self.option_order:
            return
        last = self.option_order[-1]
        existing = self.options_map[last]
        piece = text.strip()
        if not piece:
            return
        # Avoid injecting stray space between Chinese characters on wrapped lines
        if existing and _is_cjk(existing[-1]) and _is_cjk(piece[0]):
            self.options_map[last] = existing + piece
        else:
            self.options_map[last] = f"{existing} {piece}".strip()


@dataclass
class _QuestionDraft:
    topic_name: str
    stem_lines: list[str] = field(default_factory=list)
    code_lines: list[str] = field(default_factory=list)
    diagram_elements: list[PageElement] = field(default_factory=list)
    sub_drafts: list[_SubDraft] = field(default_factory=list)
    pages: set[int] = field(default_factory=set)
    last_y: float = -1.0
    last_page: int = -1


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return 0x4E00 <= code <= 0x9FFF or 0x3000 <= code <= 0x303F or 0xFF00 <= code <= 0xFFEF


def _join_wrapped_lines(lines: list[str]) -> str:
    """Join wrapped Chinese/English lines cleanly without breaking CJK words or sessions."""
    result = ""
    for raw in lines:
        part = raw.strip()
        if not part:
            continue
        if not result:
            result = part
            continue
        if _is_cjk(result[-1]) or _is_cjk(part[0]) or result[-1] in "（(【[-/":
            result += part
        else:
            result += " " + part
    # Collapse excess internal whitespace while keeping single spaces
    result = re.sub(r"[ \t]{2,}", " ", result).strip()
    return result


def _parse_inline_options(text: str, sub: _SubDraft) -> bool:
    """Parse one or more sequential options (A..D) from a single line."""
    stripped = text.strip()
    if not stripped:
        return False

    # Candidate markers like 'A.' / 'A、' / 'A．' at start or preceded by whitespace
    candidates = list(re.finditer(r"(?:^|\s+)([A-D])\s*[.、．]\s*", stripped))
    if not candidates:
        return False

    # Accept only monotonically progressing letters (A->B->C->D) starting from expected next
    expected_letters = ["A", "B", "C", "D"]
    accepted: list[re.Match[str]] = []
    seen = set(sub.options_map.keys())
    for m in candidates:
        letter = m.group(1)
        idx = expected_letters.index(letter)
        # First marker on this line must be at start of string
        if not accepted and m.start() != 0:
            return False
        if letter in seen:
            continue
        # Ensure we don't jump ahead wildly (e.g. seeing D without A/B/C unless C was on prev line)
        if idx > 0 and expected_letters[idx - 1] not in seen:
            continue
        accepted.append(m)
        seen.add(letter)

    if not accepted:
        return False

    for i, m in enumerate(accepted):
        letter = m.group(1)
        val_start = m.end()
        val_end = accepted[i + 1].start() if i + 1 < len(accepted) else len(stripped)
        sub.add_option_text(letter, stripped[val_start:val_end])
    return True


def _extract_session_and_clean_stem(stem: str) -> tuple[str | None, str]:
    """Extract normalized exam session (e.g. '2009年上半年') and return cleaned stem."""
    matches = list(_SESSION_RE.finditer(stem))
    if not matches:
        return None, stem.strip()
    # Usually the exam session sits at the very end of the stem
    last = matches[-1]
    year = last.group(1)
    half = last.group(2) or ""
    session = f"{year}年{half}" if half else f"{year}年"
    cleaned = (stem[: last.start()] + stem[last.end() :]).strip()
    cleaned = re.sub(r"[。.\s]+$", lambda m: "。" if "。" in m.group(0) else "", cleaned).strip()
    return session, cleaned or stem.strip()


def _is_new_question_after_sub(
    el: PageElement,
    draft: _QuestionDraft,
    sub: _SubDraft,
) -> bool:
    """Decide whether a non-option text line starts a new question rather than wrapping an option."""
    txt = el.text.strip()
    same_page = el.page == draft.last_page
    dy = (el.bbox[1] - draft.last_y) if same_page and draft.last_y >= 0 else 999.0

    # Clear exam session or blank marker inside text strongly signals a new stem
    has_session = bool(_SESSION_RE.search(txt))
    has_blank_ref = bool(_INLINE_BLANK_REF_RE.search(txt))

    if sub.has_d or len(sub.option_image_elements) >= 4:
        # After D (or 4 image options), almost any line after a paragraph gap or page break is a new stem
        if has_session or has_blank_ref:
            return True
        if same_page:
            return dy >= 28.0
        # Across page break: only treat as continuation of D if D looks cut off mid-sentence
        # and this line is unindented and short
        d_text = sub.options_map.get("D", "")
        if d_text and not d_text.endswith(("。", "？", "?", "）", ")", ".")):
            if el.bbox[0] < 70.0 and len(txt) <= 24 and not txt.endswith(("。", "？")):
                return False
        return True

    # Single combined formula-options image already captured under this sub-question
    if sub.option_image_elements and not sub.options_map:
        if has_session or has_blank_ref:
            return True
        if same_page and dy >= 24.0:
            return True
        if not same_page:
            return True

    # If we are still on A/B/C, only force new question on clear gap + session
    if has_session and dy >= 32.0:
        return True
    return False


def _finalize_draft(
    draft: _QuestionDraft,
    *,
    chapter_id: int,
    note_meta: ChapterNoteMetadata,
    assets_root: Path,
    diagram_hash_set: set[str],
) -> Question | None:
    """Convert a raw `_QuestionDraft` into a validated `Question` model and export WebP assets."""
    if not draft.stem_lines and not draft.diagram_elements:
        return None
    if not draft.sub_drafts:
        return None

    raw_stem = _join_wrapped_lines(draft.stem_lines)
    exam_session, cleaned_stem = _extract_session_and_clean_stem(raw_stem)
    if not cleaned_stem:
        cleaned_stem = "[图示题干]"

    code_block = "\n".join(draft.code_lines).strip() if draft.code_lines else None

    ch_assets_dir = assets_root / f"ch{chapter_id:02d}" / "diagrams"
    diagram_urls: list[str] = []
    for img_el in draft.diagram_elements:
        diagram_hash_set.add(img_el.content_hash)
        fname = f"diag_{img_el.content_hash[:12]}.webp"
        save_image_as_webp(
            img_el.image_bytes,
            ch_assets_dir / fname,
            quality=84,
            mask_corner_watermark=True,
        )
        rel_url = f"assets/ch{chapter_id:02d}/diagrams/{fname}"
        if rel_url not in diagram_urls:
            diagram_urls.append(rel_url)

    sub_questions: list[SubQuestion] = []
    any_grid2x2 = False
    options_fp_parts: list[str] = []

    # Drop empty placeholder sub-drafts caused by standalone blank numbers like `(56)` inside SQL code
    populated_labels = {
        s.label for s in draft.sub_drafts if s.options_map or s.option_image_elements
    }
    filtered_subs = [
        s
        for s in draft.sub_drafts
        if (s.options_map or s.option_image_elements) or (s.label not in populated_labels)
    ]
    if not filtered_subs:
        return None

    for sub in filtered_subs:
        opt_imgs: list[str] = []
        if sub.option_image_elements:
            # Sort 2x2 option images into row-major reading order (top-left, top-right, bottom-left, bottom-right)
            ordered_imgs = sorted(
                sub.option_image_elements,
                key=lambda im: (im.page, round(im.bbox[1] / 35.0), im.bbox[0]),
            )
            for idx, img_el in enumerate(ordered_imgs):
                diagram_hash_set.add(img_el.content_hash)
                fname = f"opt_{img_el.content_hash[:12]}.webp"
                save_image_as_webp(
                    img_el.image_bytes,
                    ch_assets_dir / fname,
                    quality=84,
                    mask_corner_watermark=True,
                )
                opt_imgs.append(f"assets/ch{chapter_id:02d}/diagrams/{fname}")
                options_fp_parts.append(img_el.content_hash[:8])

        options: list[str] = []
        if sub.options_map:
            for letter in ("A", "B", "C", "D"):
                if letter in sub.options_map:
                    options.append(sub.options_map[letter])
                    options_fp_parts.append(normalize_option(sub.options_map[letter])[:24])
        elif len(opt_imgs) == 4:
            options = ["[公式图A]", "[公式图B]", "[公式图C]", "[公式图D]"]
            any_grid2x2 = True
        elif opt_imgs:
            # Single combined image containing A/B/C/D formula options
            options = ["[公式图A]", "[公式图B]", "[公式图C]", "[公式图D]"]
            any_grid2x2 = True

        if sub.grid_header_seen or len(opt_imgs) == 4:
            any_grid2x2 = True

        sub_questions.append(
            SubQuestion(
                label=sub.label,
                options=options,
                option_images=opt_imgs,
                answer=None,
                analysis="",
            )
        )

    first_exam_no: int | None = None
    if sub_questions and sub_questions[0].label.isdigit():
        num = int(sub_questions[0].label)
        if 1 <= num <= 75:
            first_exam_no = num

    options_fp = "|".join(options_fp_parts[:12])
    uid = generate_question_uid(
        chapter_id,
        cleaned_stem,
        exam_session=exam_session,
        exam_no=first_exam_no,
        options_fingerprint=options_fp,
    )
    stem_hash = compute_stem_hash(cleaned_stem)

    return Question(
        uid=uid,
        chapter_id=chapter_id,
        topic_name=draft.topic_name,
        importance=note_meta.infer_importance(draft.topic_name),
        source_name="语雀核心库",
        exam_session=exam_session,
        exam_no=first_exam_no,
        is_multi_blank=len(sub_questions) >= 2,
        grid2x2=any_grid2x2,
        shared_stem=cleaned_stem,
        code_block=code_block,
        diagram_urls=diagram_urls,
        sub_questions=sub_questions,
        stem_hash=stem_hash,
        status="published",
        quality_flags=[],
        source_pages=sorted(draft.pages),
        analysis_image_urls=[],
    )


def parse_questions_pdf(
    questions_pdf: Path,
    *,
    chapter_id: int,
    note_meta: ChapterNoteMetadata,
    assets_root: Path,
) -> tuple[list[Question], list[TopicSummary], set[str]]:
    """Parse `章节真题.pdf` into structured `Question` records, topic summaries, and diagram hashes."""
    elements = extract_pdf_elements(questions_pdf, heading_min_size=17.5, include_images=True)
    return parse_questions_from_elements(
        elements,
        chapter_id=chapter_id,
        note_meta=note_meta,
        assets_root=assets_root,
    )


def parse_questions_from_elements(
    elements: list[PageElement],
    *,
    chapter_id: int,
    note_meta: ChapterNoteMetadata,
    assets_root: Path,
) -> tuple[list[Question], list[TopicSummary], set[str]]:
    """Pure parser operating on `PageElement` stream (facilitates unit testing without PDFs)."""
    questions: list[Question] = []
    diagram_hashes: set[str] = set()
    topic_order: list[str] = []
    current_topic = "综合考点"
    draft: _QuestionDraft | None = None

    def flush() -> None:
        nonlocal draft
        if draft is None:
            return
        q = _finalize_draft(
            draft,
            chapter_id=chapter_id,
            note_meta=note_meta,
            assets_root=assets_root,
            diagram_hash_set=diagram_hashes,
        )
        if q is not None:
            questions.append(q)
        draft = None

    for el in elements:
        if el.kind == "heading":
            flush()
            heading_txt = unicodedata.normalize("NFKC", el.text).strip()
            if heading_txt:
                current_topic = heading_txt
                if current_topic not in topic_order:
                    topic_order.append(current_topic)
            continue

        if el.kind == "image":
            if draft is None:
                draft = _QuestionDraft(topic_name=current_topic)

            # Decide whether this image belongs to current sub-question options, stem diagrams, or next question
            if draft.sub_drafts:
                cur_sub = draft.sub_drafts[-1]
                same_page = el.page == draft.last_page
                dy = (el.bbox[1] - draft.last_y) if same_page and draft.last_y >= 0 else 999.0
                if cur_sub.has_d or len(cur_sub.option_image_elements) >= 4:
                    # Previous question is complete -> image starts next question (e.g. inline formula or figure)
                    flush()
                    draft = _QuestionDraft(topic_name=current_topic)
                    draft.diagram_elements.append(el)
                elif not cur_sub.options_map and (
                    cur_sub.grid_header_seen
                    or len(cur_sub.option_image_elements) < 4
                ):
                    # Option image(s) for 2x2 grid or combined formula options
                    if cur_sub.option_image_elements and not cur_sub.grid_header_seen and dy >= 28.0:
                        # Single combined option image was already attached; this starts next question
                        flush()
                        draft = _QuestionDraft(topic_name=current_topic)
                        draft.diagram_elements.append(el)
                    else:
                        cur_sub.option_image_elements.append(el)
                else:
                    draft.diagram_elements.append(el)
            else:
                draft.diagram_elements.append(el)

            draft.pages.add(el.page)
            draft.last_y = el.bbox[3]
            draft.last_page = el.page
            continue

        # Text element
        txt = el.text.strip()
        if not txt:
            continue

        if draft is None:
            draft = _QuestionDraft(topic_name=current_topic)

        # 1. Check blank header like `（51）` or `（51）A. ...`
        blank_m = _BLANK_HEADER_RE.match(txt)
        if blank_m:
            label = blank_m.group(1)
            rest = blank_m.group(2).strip()
            # Guard: ensure this is a blank header rather than a stem starting with "(51)..."
            is_blank_header = (
                not rest
                or bool(_OPTION_START_RE.match(rest))
                or len(rest) <= 4
            )
            if is_blank_header:
                # If we already saw the same blank label and completed options, this could be rare repeat
                new_sub = _SubDraft(label=label)
                if rest:
                    _parse_inline_options(rest, new_sub)
                draft.sub_drafts.append(new_sub)
                draft.pages.add(el.page)
                draft.last_y = el.bbox[3]
                draft.last_page = el.page
                continue

        # 2. Check 2x2 grid headers (`A`, `B`, `C`, `D`, `A B`, `C D`) when inside a sub-question
        if draft.sub_drafts and (
            _GRID_AB_RE.match(txt) or _GRID_CD_RE.match(txt) or txt in ("A", "B", "C", "D")
        ):
            cur_sub = draft.sub_drafts[-1]
            if not cur_sub.options_map:
                cur_sub.grid_header_seen = True
                draft.pages.add(el.page)
                draft.last_y = el.bbox[3]
                draft.last_page = el.page
                continue

        # 3. Check option line `A. ...` / `B. ...` / `C. ...` / `D. ...`
        opt_m = _OPTION_START_RE.match(txt)
        if opt_m:
            letter = opt_m.group(1)
            if not draft.sub_drafts:
                # Option appeared without explicit blank line -> infer label from stem
                refs = _INLINE_BLANK_REF_RE.findall(" ".join(draft.stem_lines))
                inferred = refs[-1] if refs else "1"
                draft.sub_drafts.append(_SubDraft(label=inferred))
            cur_sub = draft.sub_drafts[-1]
            if letter in cur_sub.options_map and letter == "A":
                # New sub-question without blank header
                draft.sub_drafts.append(_SubDraft(label=str(len(draft.sub_drafts) + 1)))
                cur_sub = draft.sub_drafts[-1]
            if _parse_inline_options(txt, cur_sub):
                draft.pages.add(el.page)
                draft.last_y = el.bbox[3]
                draft.last_page = el.page
                continue

        # 4. Decide whether text continues stem, continues option, or starts a new question
        if draft.sub_drafts:
            cur_sub = draft.sub_drafts[-1]
            if _is_new_question_after_sub(el, draft, cur_sub):
                flush()
                draft = _QuestionDraft(topic_name=current_topic)
                draft.stem_lines.append(txt)
            else:
                if cur_sub.option_order:
                    cur_sub.append_to_last_option(txt)
                else:
                    # Text inside sub before options (rare inline sub-prompt)
                    draft.stem_lines.append(txt)
        else:
            if _SQL_LINE_RE.match(txt) and draft.stem_lines:
                draft.code_lines.append(txt)
            else:
                draft.stem_lines.append(txt)

        draft.pages.add(el.page)
        draft.last_y = el.bbox[3]
        draft.last_page = el.page

    flush()

    # Build ordered topic summaries
    counts: dict[str, int] = {}
    for q in questions:
        counts[q.topic_name] = counts.get(q.topic_name, 0) + 1
        if q.topic_name not in topic_order:
            topic_order.append(q.topic_name)

    topics = [
        TopicSummary(
            name=name,
            importance=note_meta.infer_importance(name),
            question_count=counts.get(name, 0),
            sort_order=idx,
        )
        for idx, name in enumerate(topic_order)
        if counts.get(name, 0) > 0
    ]

    return questions, topics, diagram_hashes
