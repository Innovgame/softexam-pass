"""Deterministic UID generation and normalized stem hashing."""

from __future__ import annotations

import hashlib
import re
import unicodedata

# Strip exam session annotations like （2009年上半年）, (2018年下半年), （2020年）
_SESSION_RE = re.compile(
    r"[（(]\s*(?:19|20)\d{2}\s*年?\s*(?:[上下]半年|上半年|下半年)?\s*[）)]"
)
# Strip blank numbers like （51）, (52), （ 34 ）, （①）, (1)
_BLANK_NUM_RE = re.compile(r"[（(]\s*\d{1,3}\s*[）)]")
# Keep only CJK characters, ASCII letters, and digits
_NON_ALNUM_CJK_RE = re.compile(r"[^\w\u4e00-\u9fff]+", re.UNICODE)


def normalize_stem(text: str) -> str:
    """Normalize a question stem for exact/fuzzy deduplication.

    Removes exam session tags, blank numbers like (51), whitespace, and punctuation,
    and folds full-width ASCII / uppercase letters via NFKC + lower().
    """
    if not text:
        return ""
    norm = unicodedata.normalize("NFKC", text)
    norm = _SESSION_RE.sub("", norm)
    norm = _BLANK_NUM_RE.sub("", norm)
    norm = norm.lower()
    norm = _NON_ALNUM_CJK_RE.sub("", norm)
    norm = norm.replace("_", "")
    return norm


def normalize_option(text: str) -> str:
    """Normalize an option string (strip leading 'A.' / 'A、' and punctuation)."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFKC", text).strip()
    norm = re.sub(r"^[A-Da-d]\s*[.、．:：)]\s*", "", norm)
    norm = _NON_ALNUM_CJK_RE.sub("", norm.lower()).replace("_", "")
    return norm


def compute_stem_hash(shared_stem: str, disambiguator: str = "") -> str:
    """Compute canonical 64-char SHA-256 stem fingerprint.

    When `disambiguator` is empty, hashes purely `normalize_stem(shared_stem)`.
    If two genuinely distinct questions share an identical generic stem (e.g.
    "以下关于软件测试的叙述中，不正确的是" with different options), callers can
    pass a normalized options fingerprint as `disambiguator`.
    """
    payload = normalize_stem(shared_stem)
    if disambiguator:
        payload = f"{payload}::{disambiguator}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def generate_question_uid(
    chapter_id: int,
    shared_stem: str,
    *,
    exam_session: str | None = None,
    exam_no: int | None = None,
    options_fingerprint: str = "",
) -> str:
    """Generate a deterministic, immutable business primary key `question_uid`.

    Re-running ETL on the same question (even if topic names or ordering change)
    always produces the exact same `question_uid`, protecting user progress/flags.
    """
    norm_stem = normalize_stem(shared_stem)
    session_key = unicodedata.normalize("NFKC", exam_session or "").strip()
    no_key = str(exam_no) if exam_no is not None else ""
    seed = f"ch{chapter_id:02d}|{session_key}|{no_key}|{norm_stem}|{options_fingerprint}"
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]
    return f"q_ch{chapter_id:02d}_{digest}"


def generate_vocab_uid(en: str) -> str:
    """Generate a deterministic UID for a Chapter 15 English vocabulary card."""
    norm = unicodedata.normalize("NFKC", en).strip().lower()
    norm = re.sub(r"\s+", " ", norm)
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:14]
    return f"vocab_en_{digest}"
