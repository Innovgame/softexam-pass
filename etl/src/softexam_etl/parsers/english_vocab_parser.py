"""Dedicated parser for Chapter 15 `计算机专业英语（5分）.pdf` (SOP + bilingual vocab cards)."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from softexam_etl.parsers.ocr import OCRBackend, OCRLine, OCRResult
from softexam_etl.parsers.pdf_blocks import PageElement, extract_pdf_elements
from softexam_etl.schemas import VocabBundle, VocabCard
from softexam_etl.uid import generate_vocab_uid


_WATERMARK_RE = re.compile(r"[@＠]?\s*酥\s*肉")
_NUMBERED_ITEM_RE = re.compile(r"(?:^|\n)\s*(?:[（(]\s*(\d+)\s*[）)]|(\d+)\s*[.、．])\s*")
_HAS_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_HAS_LATIN_RE = re.compile(r"[A-Za-z]")
# Split `english term 中文释义` at the first CJK character boundary
_EN_ZH_SPLIT_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9\s\-_/+&.,()'（）]*?)\s*([\u4e00-\u9fff].*)$")

# Common Vision OCR letter typos on English CS terms
_EN_OCR_FIXES: tuple[tuple[str, str], ...] = (
    ("architecfural", "architectural"),
    ("architecfure", "architecture"),
    ("funcfion", "function"),
    ("inierface", "interface"),
    ("objecf", "object"),
    ("sysfem", "system"),
    ("sofware", "software"),
)

_ZH_OCR_FIXES: tuple[tuple[str, str], ...] = (
    ("程厅", "程序"),
    ("数掘", "数据"),
    ("系绕", "系统"),
    ("接回", "接口"),
    ("内容钓", "内容的"),
    ("至关重要前", "至关重要的"),
)


def _infer_vocab_category(en: str, zh: str) -> str:
    """Assign a concise softexam domain category to each CS English vocabulary card."""
    text = f"{en.lower()} {zh}"
    if any(
        k in text
        for k in (
            "class",
            "object",
            "uml",
            "actor",
            "use case",
            "inheritance",
            "polymorph",
            "encapsulat",
            "aggregat",
            "composit",
            "generaliz",
            "interface",
            "类",
            "对象",
            "用例",
            "泛化",
            "聚合",
        )
    ):
        return "面向对象与UML"
    if any(
        k in text
        for k in (
            "test",
            "require",
            "design",
            "model",
            "process",
            "agile",
            "cmm",
            "quality",
            "maintain",
            "config",
            "defect",
            "review",
            "iteration",
            "prototype",
            "测试",
            "需求",
            "维护",
            "迭代",
            "评审",
            "软件工程",
        )
    ):
        return "软件工程与测试"
    if any(
        k in text
        for k in (
            "database",
            "sql",
            "table",
            "query",
            "schema",
            "transaction",
            "index",
            "relation",
            "entity",
            "key",
            "data",
            "数据库",
            "关系",
            "事务",
            "实体",
        )
    ):
        return "数据库与数据"
    if any(
        k in text
        for k in (
            "network",
            "protocol",
            "tcp",
            "ip",
            "http",
            "security",
            "encrypt",
            "cipher",
            "firewall",
            "packet",
            "route",
            "socket",
            "网络",
            "协议",
            "安全",
            "加密",
        )
    ):
        return "网络与信息安全"
    if any(
        k in text
        for k in (
            "architect",
            "component",
            "deploy",
            "system",
            "memory",
            "cache",
            "cpu",
            "thread",
            "kernel",
            "compile",
            "algorithm",
            "tree",
            "graph",
            "构架",
            "架构",
            "构件",
            "算法",
            "内存",
            "线程",
        )
    ):
        return "系统架构与算法"
    return "核心高频词"


def _parse_sop_points(ocr_res: OCRResult) -> list[str]:
    """Parse numbered SOP tips or steps from a Page 1 image OCR result."""
    clean_lines: list[str] = []
    for ln in sorted(ocr_res.lines, key=lambda l: (l.bbox[1], l.bbox[0])):
        txt = _WATERMARK_RE.sub("", ln.text).strip()
        if not txt:
            continue
        if ln.bbox[0] > 0.84 and ln.bbox[1] > 0.88 and len(txt) <= 6:
            continue
        clean_lines.append(txt)

    if not clean_lines:
        return []

    raw = "\n".join(clean_lines)
    matches = list(_NUMBERED_ITEM_RE.finditer(raw))
    if not matches:
        return ["".join(clean_lines)]

    points: list[str] = []
    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        segment_lines = [s.strip() for s in raw[start:end].splitlines() if s.strip()]
        joined = ""
        for part in segment_lines:
            if not joined:
                joined = part
            elif ord(joined[-1]) > 127 or ord(part[0]) > 127:
                joined += part
            else:
                joined += " " + part
        for bad, good in _ZH_OCR_FIXES:
            joined = joined.replace(bad, good)
        if joined:
            points.append(joined)
    return points


def _clean_en(text: str) -> str:
    s = unicodedata.normalize("NFKC", text).strip()
    s = re.sub(r"\s+", " ", s)
    s = s.rstrip(":：-— ")
    for bad, good in _EN_OCR_FIXES:
        s = re.sub(re.escape(bad), good, s, flags=re.IGNORECASE)
    return s.strip()


def _clean_zh(text: str) -> str:
    s = text.strip()
    s = _WATERMARK_RE.sub("", s).strip()
    for bad, good in _ZH_OCR_FIXES:
        s = s.replace(bad, good)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_two_column_vocab_ocr(ocr_res: OCRResult, source_page: int) -> list[tuple[str, str, int]]:
    """Split a two-column bilingual vocab image OCR result into `(en, zh, source_page)` pairs."""
    valid_lines: list[OCRLine] = []
    for ln in ocr_res.lines:
        txt = _WATERMARK_RE.sub("", ln.text).strip()
        if not txt:
            continue
        # Drop bottom-right watermark corner
        if ln.bbox[0] > 0.85 and ln.bbox[1] > 0.90:
            continue
        valid_lines.append(OCRLine(text=txt, bbox=ln.bbox, confidence=ln.confidence))

    if not valid_lines:
        return []

    # Determine if the image is two-column (significant lines starting past x=0.45)
    right_col = [ln for ln in valid_lines if ln.bbox[0] >= 0.45]
    left_col = [ln for ln in valid_lines if ln.bbox[0] < 0.45]
    columns = [left_col, right_col] if right_col else [valid_lines]

    pairs: list[tuple[str, str, int]] = []
    for col in columns:
        col_sorted = sorted(col, key=lambda l: (l.bbox[1], l.bbox[0]))
        pending_en = ""
        pending_zh = ""

        def flush_pair() -> None:
            nonlocal pending_en, pending_zh
            en_c = _clean_en(pending_en)
            zh_c = _clean_zh(pending_zh)
            if en_c and zh_c and _HAS_LATIN_RE.search(en_c) and _HAS_CJK_RE.search(zh_c):
                pairs.append((en_c, zh_c, source_page))
            pending_en = ""
            pending_zh = ""

        for ln in col_sorted:
            txt = ln.text.strip()
            has_latin = bool(_HAS_LATIN_RE.search(txt))
            has_cjk = bool(_HAS_CJK_RE.search(txt))

            if has_latin and has_cjk:
                m = _EN_ZH_SPLIT_RE.match(txt)
                if m:
                    flush_pair()
                    pending_en = m.group(1)
                    pending_zh = m.group(2)
                    continue
                # Line starts with CJK but contains Latin acronym (continuation of previous zh)
                if pending_en:
                    pending_zh = (pending_zh + txt).strip()
                    continue
            elif has_cjk and not has_latin:
                # Wrapped Chinese continuation line (e.g. `编程接口` under `API 应用程序`)
                if pending_en:
                    pending_zh = (pending_zh + txt).strip()
                continue
            elif has_latin and not has_cjk:
                # English-only line (rare wrap of a long English term before its Chinese line)
                if pending_en and not pending_zh:
                    pending_en = f"{pending_en} {txt}".strip()
                else:
                    flush_pair()
                    pending_en = txt
                continue

        flush_pair()

    return pairs


def parse_english_vocab_pdf(
    pdf_path: Path,
    *,
    ocr_backend: OCRBackend,
    version: int = 1,
) -> tuple[VocabBundle, dict[str, int]]:
    """Parse Chapter 15 `计算机专业英语（5分）.pdf` into a validated `VocabBundle`."""
    elements = extract_pdf_elements(pdf_path, heading_min_size=17.5, include_images=True)

    intro_notes: list[str] = []
    section = "intro"
    sop_tip_imgs: list[PageElement] = []
    sop_step_imgs: list[PageElement] = []
    vocab_imgs: list[PageElement] = []
    pages_seen: set[int] = set()

    for el in elements:
        pages_seen.add(el.page)
        if el.kind == "heading":
            h = el.text.strip()
            if "答题要领" in h:
                section = "tips"
            elif "答题步骤" in h:
                section = "steps"
            elif "词汇" in h:
                section = "vocab"
            continue

        if el.kind == "text" and section == "intro":
            txt = el.text.strip()
            if txt:
                intro_notes.append(txt)
            continue

        if el.kind == "image":
            if section == "tips":
                sop_tip_imgs.append(el)
            elif section == "steps":
                sop_step_imgs.append(el)
            else:
                vocab_imgs.append(el)

    # Batch OCR all images in one pass
    img_batch: dict[str, bytes] = {}
    for el in sop_tip_imgs + sop_step_imgs + vocab_imgs:
        img_batch.setdefault(el.content_hash, el.image_bytes)

    ocr_map = ocr_backend.recognize_batch(img_batch) if img_batch else {}

    sop_tips: list[str] = []
    for el in sop_tip_imgs:
        res = ocr_map.get(el.content_hash)
        if res:
            sop_tips.extend(_parse_sop_points(res))

    sop_steps: list[str] = []
    for el in sop_step_imgs:
        res = ocr_map.get(el.content_hash)
        if res:
            sop_steps.extend(_parse_sop_points(res))

    cards: list[VocabCard] = []
    seen_en: set[str] = set()
    duplicates_removed = 0

    for el in vocab_imgs:
        res = ocr_map.get(el.content_hash)
        if not res:
            continue
        for en, zh, page_no in parse_two_column_vocab_ocr(res, el.page):
            norm_en = en.lower().strip()
            if norm_en in seen_en:
                duplicates_removed += 1
                continue
            seen_en.add(norm_en)
            cards.append(
                VocabCard(
                    uid=generate_vocab_uid(en),
                    en=en,
                    zh=zh,
                    category=_infer_vocab_category(en, zh),
                    source_page=page_no,
                )
            )

    bundle = VocabBundle(
        chapter_id=15,
        name="计算机专业英语",
        score_label="固定5分",
        version=version,
        intro_notes=intro_notes,
        sop_tips=sop_tips,
        sop_steps=sop_steps,
        cards=cards,
    )
    stats = {
        "sop_tips_count": len(sop_tips),
        "sop_steps_count": len(sop_steps),
        "total_cards": len(cards),
        "duplicates_removed": duplicates_removed,
        "pages_processed": len(pages_seen),
    }
    return bundle, stats
