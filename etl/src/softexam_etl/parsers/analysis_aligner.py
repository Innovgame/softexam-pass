"""Align answers and explanations from `章节真题解析.pdf` using macOS Vision OCR."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

import pymupdf

from softexam_etl.parsers.ocr import OCRBackend, OCRResult, VLMRefinerHook
from softexam_etl.parsers.pdf_blocks import (
    PageElement,
    extract_page_highlight_rects,
    extract_pdf_elements,
    save_image_as_webp,
)
from softexam_etl.schemas import Question
from softexam_etl.uid import normalize_stem


_BLANK_HEADER_RE = re.compile(r"^[（(]\s*(\d{1,3})\s*[）)]\s*(.*)$")
_OPTION_START_RE = re.compile(r"^([A-D])\s*[.、．:：]\s*(.*)$")
_SESSION_RE = re.compile(r"[（(]\s*((?:19|20)\d{2})\s*年?\s*([上下]半年)?\s*[）)]")
_INLINE_BLANK_REF_RE = re.compile(r"[（(]\s*(\d{1,3})\s*[）)]")
_GRID_LABEL_RE = re.compile(r"^(?:A(?:\s+B)?|C(?:\s+D)?|[A-D])$")

# OCR parsing regexes for answer extraction
_ANSWER_SECTION_RE = re.compile(r"(?:参考答案|参考管案|正确答案|答案)\s*[:：]?\s*", re.IGNORECASE)
_PAIR_ANS_RE = re.compile(r"[（(]\s*(\d{1,3})\s*[）)]\s*[:：]?\s*([A-Da-d])")
_INLINE_STEM_ANS_RE = re.compile(r"[（(]\s*(\d{1,3})\s*[）)]\s*([A-D])(?=\s|[^A-Za-z]|$)")
_WATERMARK_RE = re.compile(r"[@＠]?\s*酥\s*肉")

# Gentle cleanup for frequent tiny Vision OCR confusions on 692px screenshots
_OCR_TYPO_FIXES: tuple[tuple[str, str], ...] = (
    ("参考管案", "参考答案"),
    ("参考答家", "参考答案"),
    ("程厅", "程序"),
    ("掌握钓", "掌握的"),
    ("内容钓", "内容的"),
    ("丰富钓", "丰富的"),
    ("中钓", "中的"),
    ("结构钓", "结构的"),
    ("至关重要前", "至关重要的"),
    ("实例时内容", "实例的内容"),
)


@dataclass
class _AnalysisBlock:
    topic_name: str
    stem_lines: list[str] = field(default_factory=list)
    inline_answers: dict[str, str] = field(default_factory=dict)
    highlighted_answers: dict[str, str] = field(default_factory=dict)
    highlighted_ordered: list[str] = field(default_factory=list)
    current_blank_label: str | None = None
    analysis_images: list[PageElement] = field(default_factory=list)
    analysis_text_lines: list[str] = field(default_factory=list)
    seen_option: bool = False
    seen_d_or_analysis: bool = False
    last_y: float = -1.0
    last_page: int = -1


def _display_width(s: str) -> float:
    return sum(2.0 if ord(ch) > 127 else 1.0 for ch in s)


def _detect_highlighted_option_letter(
    el: PageElement,
    page_highlights: list[tuple[float, float, float, float]],
) -> str | None:
    """Return 'A'..'D' if an option on `el` overlaps a Yuque yellow highlight rect."""
    if not page_highlights:
        return None
    ey0, ey1 = el.bbox[1], el.bbox[3]
    overlapping = [
        r for r in page_highlights if min(r[3], ey1) - max(r[1], ey0) >= 4.0
    ]
    if not overlapping:
        return None

    txt = el.text.strip()
    # Find option markers (`A.`, `B.`, `C.`, `D.`) in the text line
    markers = list(re.finditer(r"(?:^|\s+|[）)])([A-D])\s*[.、．]\s*", txt))
    if not markers:
        return None
    if len(markers) == 1:
        return markers[0].group(1).upper()

    # Multiple options on one line -> map each option's character span to PDF x-coordinates
    total_w = max(_display_width(txt), 1.0)
    ex0, ex1 = el.bbox[0], el.bbox[2]
    line_span = max(ex1 - ex0, 1.0)

    best_letter: str | None = None
    best_overlap = 0.0
    for idx, m in enumerate(markers):
        seg_start = m.start(1)
        seg_end = markers[idx + 1].start(1) if idx + 1 < len(markers) else len(txt)
        sx0 = ex0 + line_span * (_display_width(txt[:seg_start]) / total_w)
        sx1 = ex0 + line_span * (_display_width(txt[:seg_end]) / total_w)
        for rx0, _, rx1, _ in overlapping:
            ov = min(sx1, rx1) - max(sx0, rx0)
            if ov > best_overlap:
                best_overlap = ov
                best_letter = m.group(1).upper()
    return best_letter if best_overlap >= 4.0 else None


def _clean_ocr_text(text: str) -> str:
    """Clean watermark noise and minor OCR artifacts from explanation text."""
    out = _WATERMARK_RE.sub("", text)
    for bad, good in _OCR_TYPO_FIXES:
        out = out.replace(bad, good)
    # Remove standalone watermark lines and collapse excessive blank lines
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    joined = "\n".join(lines)
    return joined.strip()


def parse_ocr_answer_and_analysis(ocr_texts: list[str]) -> tuple[dict[str, str], list[str], str]:
    """Extract per-blank answers (`{label: 'A'}`), ordered fallback answers, and clean analysis text."""
    combined = "\n".join(_clean_ocr_text(t) for t in ocr_texts if t.strip()).strip()
    if not combined:
        return {}, [], ""

    per_blank: dict[str, str] = {}
    ordered_letters: list[str] = []

    # 1. Focus on everything after '参考答案' first (highest precision)
    ans_matches = list(_ANSWER_SECTION_RE.finditer(combined))
    analysis_body = combined
    if ans_matches:
        tail = combined[ans_matches[-1].end() :]
        analysis_body = combined[: ans_matches[0].start()].strip()
        for m in _PAIR_ANS_RE.finditer(tail):
            per_blank[m.group(1)] = m.group(2).upper()
            ordered_letters.append(m.group(2).upper())

        if not ordered_letters:
            # Handle plain answer lines like 'A' or 'A、B' or 'B  C' or '答案：C'
            first_tail_lines = " ".join(tail.splitlines()[:3])
            for m in re.finditer(r"(?<![A-Za-z])([A-D])(?![A-Za-z])", first_tail_lines.upper()):
                ordered_letters.append(m.group(1))
    else:
        # Fallback: scan entire OCR text for `(51) C` style answer patterns
        for m in _PAIR_ANS_RE.finditer(combined):
            per_blank[m.group(1)] = m.group(2).upper()
            ordered_letters.append(m.group(2).upper())

    # Polish explanation body: drop leading '试题（51）分析' header and stitch wrapped CJK lines
    body_lines = []
    for ln in analysis_body.splitlines():
        s = ln.strip()
        if not s:
            continue
        if re.match(r"^试题[（(][^）)]+[）)]分析$", s):
            continue
        body_lines.append(s)

    cleaned_analysis = _stitch_cjk_paragraphs(body_lines)
    return per_blank, ordered_letters, cleaned_analysis


def _stitch_cjk_paragraphs(lines: list[str]) -> str:
    """Rejoin wrapped OCR lines into readable Chinese paragraphs."""
    if not lines:
        return ""
    paragraphs: list[str] = []
    buf = ""
    for ln in lines:
        if not buf:
            buf = ln
            continue
        # Start new paragraph on numbered items or explicit endings
        if re.match(r"^(?:[（(]?\d+[）).、]|[A-D][.、．]|因此|综上|本题|由题意|故)", ln) and buf.endswith(
            ("。", "！", "？", "：", ":")
        ):
            paragraphs.append(buf)
            buf = ln
            continue
        if ord(buf[-1]) > 127 or ord(ln[0]) > 127:
            buf += ln
        else:
            buf += " " + ln
    if buf:
        paragraphs.append(buf)
    return "\n".join(paragraphs)


def _extract_analysis_blocks(
    analysis_pdf: Path,
    question_diagram_hashes: set[str],
) -> list[_AnalysisBlock]:
    """Segment `章节真题解析.pdf` into per-question blocks with their analysis images & yellow highlights."""
    elements = extract_pdf_elements(analysis_pdf, heading_min_size=17.5, include_images=True)
    page_highlights: dict[int, list[tuple[float, float, float, float]]] = {}
    doc = pymupdf.open(analysis_pdf)
    try:
        for pi, page in enumerate(doc):
            rects = extract_page_highlight_rects(page)
            if rects:
                page_highlights[pi + 1] = rects
    finally:
        doc.close()

    blocks: list[_AnalysisBlock] = []
    current_topic = "综合考点"
    cur: _AnalysisBlock | None = None

    def flush() -> None:
        nonlocal cur
        if cur is not None and (cur.stem_lines or cur.analysis_images):
            blocks.append(cur)
        cur = None

    for el in elements:
        if el.kind == "heading":
            flush()
            current_topic = unicodedata.normalize("NFKC", el.text).strip() or current_topic
            continue

        if el.kind == "image":
            is_q_diagram = el.content_hash in question_diagram_hashes
            if is_q_diagram:
                # Question diagram (or inline formula) -> if we already collected analysis images for prev question, start new block
                if cur is not None and cur.analysis_images:
                    flush()
                if cur is None:
                    cur = _AnalysisBlock(topic_name=current_topic)
            else:
                # Non-diagram image in 解析.pdf => answer & analysis screenshot!
                if cur is None:
                    cur = _AnalysisBlock(topic_name=current_topic)
                cur.analysis_images.append(el)
                cur.seen_d_or_analysis = True
            cur.last_y = el.bbox[3]
            cur.last_page = el.page
            continue

        txt = el.text.strip()
        if not txt:
            continue

        # Capture accidental inline answers in 解析.pdf stems like `与（52）B`
        inline_hits = _INLINE_STEM_ANS_RE.findall(txt)

        blank_m = _BLANK_HEADER_RE.match(txt)
        is_blank_line = bool(
            blank_m
            and (
                not blank_m.group(2).strip()
                or bool(_OPTION_START_RE.match(blank_m.group(2).strip()))
                or len(blank_m.group(2).strip()) <= 4
            )
        )
        is_opt_line = bool(_OPTION_START_RE.match(txt)) or bool(_GRID_LABEL_RE.match(txt))

        # Check if we should start a new question block
        if cur is not None and cur.analysis_images and not _ANSWER_SECTION_RE.match(txt):
            # After analysis image(s), any non-analysis text starts the next question
            flush()

        if cur is None:
            cur = _AnalysisBlock(topic_name=current_topic)

        if is_blank_line or is_opt_line:
            cur.seen_option = True
            if is_blank_line and blank_m is not None:
                cur.current_blank_label = blank_m.group(1)
            # Detect Yuque yellow highlight answer directly from PDF vector drawings
            hl_letter = _detect_highlighted_option_letter(
                el, page_highlights.get(el.page, [])
            )
            if hl_letter:
                if cur.current_blank_label:
                    cur.highlighted_answers[cur.current_blank_label] = hl_letter
                cur.highlighted_ordered.append(hl_letter)
            if txt.startswith("D.") or txt.startswith("D、") or " D." in txt or " D、" in txt:
                cur.seen_d_or_analysis = True
        else:
            same_page = el.page == cur.last_page
            dy = (el.bbox[1] - cur.last_y) if same_page and cur.last_y >= 0 else 999.0
            if cur.seen_d_or_analysis and (
                bool(_SESSION_RE.search(txt))
                or bool(_INLINE_BLANK_REF_RE.search(txt))
                or (same_page and dy >= 28.0)
                or not same_page
            ):
                # New question started even if previous question had text-only or missing analysis image
                if _ANSWER_SECTION_RE.search(txt):
                    cur.analysis_text_lines.append(txt)
                else:
                    flush()
                    cur = _AnalysisBlock(topic_name=current_topic)
                    cur.stem_lines.append(txt)
            elif not cur.seen_option:
                cur.stem_lines.append(txt)
                for lbl, ans in inline_hits:
                    cur.inline_answers[lbl] = ans
            elif _ANSWER_SECTION_RE.search(txt) or "分析" in txt[:12]:
                cur.analysis_text_lines.append(txt)

        cur.last_y = el.bbox[3]
        cur.last_page = el.page

    flush()
    return blocks


def align_analysis_pdf(
    questions: list[Question],
    analysis_pdf: Path | None,
    *,
    chapter_id: int,
    question_diagram_hashes: set[str],
    assets_root: Path,
    ocr_backend: OCRBackend,
    vlm_hook: VLMRefinerHook | None = None,
) -> list[Question]:
    """Align answers, explanations, and proof screenshots from `章节真题解析.pdf` onto `questions`."""
    if analysis_pdf is None or not analysis_pdf.is_file() or not questions:
        return questions

    blocks = _extract_analysis_blocks(analysis_pdf, question_diagram_hashes)
    if not blocks:
        return questions

    # 1. Batch OCR all unique analysis images once
    unique_imgs: dict[str, bytes] = {}
    for blk in blocks:
        for img_el in blk.analysis_images:
            unique_imgs.setdefault(img_el.content_hash, img_el.image_bytes)

    ocr_map: dict[str, OCRResult] = ocr_backend.recognize_batch(unique_imgs) if unique_imgs else {}

    # 2. Precompute normalized keys & parsed answers for each analysis block
    parsed_blocks: list[dict[str, object]] = []
    analysis_assets_dir = assets_root / f"ch{chapter_id:02d}" / "analysis"

    for idx, blk in enumerate(blocks):
        raw_stem = "".join(blk.stem_lines)
        sess_m = list(_SESSION_RE.finditer(raw_stem))
        session = None
        if sess_m:
            m = sess_m[-1]
            session = f"{m.group(1)}年{m.group(2) or ''}"
        norm_stem = normalize_stem(raw_stem)

        ocr_texts: list[str] = list(blk.analysis_text_lines)
        img_urls: list[str] = []
        for img_el in blk.analysis_images:
            res = ocr_map.get(img_el.content_hash)
            if res and res.full_text:
                ocr_texts.append(res.full_text)
            fname = f"ans_{img_el.content_hash[:12]}.webp"
            save_image_as_webp(
                img_el.image_bytes,
                analysis_assets_dir / fname,
                quality=82,
                mask_corner_watermark=True,
            )
            img_urls.append(f"assets/ch{chapter_id:02d}/analysis/{fname}")

        per_blank, ordered_letters, analysis_text = parse_ocr_answer_and_analysis(ocr_texts)
        # Prefer Yuque yellow-highlighted option answers when OCR lacked explicit `参考答案`
        for lbl, ans in blk.highlighted_answers.items():
            per_blank.setdefault(lbl, ans)
        if not ordered_letters and blk.highlighted_ordered:
            ordered_letters = list(blk.highlighted_ordered)
        # Merge inline fallback answers (only when neither OCR nor highlight found that blank)
        for lbl, ans in blk.inline_answers.items():
            per_blank.setdefault(lbl, ans)

        parsed_blocks.append(
            {
                "idx": idx,
                "topic": blk.topic_name,
                "session": session,
                "norm_stem": norm_stem,
                "per_blank": per_blank,
                "ordered_letters": ordered_letters,
                "analysis_text": analysis_text,
                "img_urls": img_urls,
            }
        )

    # 3. Align each canonical question to its best matching analysis block
    used_indices: set[int] = set()
    updated_questions: list[Question] = []

    for q in questions:
        q_norm = normalize_stem(q.shared_stem)
        best_blk: dict[str, object] | None = None
        best_score = 0.0

        for cand in parsed_blocks:
            c_idx = int(cand["idx"])  # type: ignore[arg-type]
            c_norm = str(cand["norm_stem"])
            if not c_norm and not q_norm:
                continue

            score = 0.0
            if q_norm and c_norm and q_norm == c_norm:
                score = 1.0
            elif q_norm and c_norm:
                if q_norm in c_norm or c_norm in q_norm:
                    shorter = min(len(q_norm), len(c_norm))
                    longer = max(len(q_norm), len(c_norm))
                    score = 0.85 + 0.14 * (shorter / max(longer, 1))
                else:
                    score = SequenceMatcher(None, q_norm, c_norm).ratio()

            # Boost when topic & exam_session match; slight penalty if already matched to another question
            if cand["topic"] == q.topic_name:
                score += 0.06
            if q.exam_session and cand["session"] == q.exam_session:
                score += 0.08
            if c_idx in used_indices:
                score -= 0.12

            if score > best_score:
                best_score = score
                best_blk = cand

        if best_blk is not None and best_score >= 0.72:
            used_indices.add(int(best_blk["idx"]))  # type: ignore[arg-type]
            per_blank: dict[str, str] = dict(best_blk["per_blank"])  # type: ignore[arg-type]
            ordered: list[str] = list(best_blk["ordered_letters"])  # type: ignore[arg-type]
            analysis_text = str(best_blk["analysis_text"])
            img_urls: list[str] = list(best_blk["img_urls"])  # type: ignore[arg-type]

            new_subs = []
            for s_idx, sub in enumerate(q.sub_questions):
                ans = per_blank.get(sub.label)
                if ans is None and s_idx < len(ordered):
                    ans = ordered[s_idx]
                if ans not in ("A", "B", "C", "D"):
                    ans = None
                new_subs.append(
                    sub.model_copy(
                        update={
                            "answer": ans,
                            "analysis": analysis_text or sub.analysis,
                        }
                    )
                )

            q = q.model_copy(
                update={
                    "sub_questions": new_subs,
                    "analysis_image_urls": img_urls,
                }
            )
        elif vlm_hook and vlm_hook.enabled:
            vlm_hook.refine_formula_question(q.shared_stem, [], "")

        updated_questions.append(q)

    return updated_questions
