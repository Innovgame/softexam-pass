"""Environment configuration and 1..15 golden chapter registry."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class ChapterMeta:
    """Immutable metadata for a chapter in the 1->15 five-stage golden pass order."""

    chapter_id: int
    stage_no: int
    stage_name: str
    name: str
    score_label: str
    dir_prefix: str
    is_vocab_only: bool = False


# Strictly locked to the 1->15 five-stage golden pass order (AGENTS.md Guardrail #2)
CHAPTER_REGISTRY: dict[int, ChapterMeta] = {
    1: ChapterMeta(1, 1, "底层地基", "计算机系统", "5-6分", "1计算机系统"),
    2: ChapterMeta(2, 1, "底层地基", "程序设计语言", "固定6分", "2程序设计语言"),
    3: ChapterMeta(3, 2, "速拿高ROI", "知识产权", "2-3分", "3知识产权"),
    4: ChapterMeta(4, 2, "速拿高ROI", "数据库", "固定6分", "4数据库"),
    5: ChapterMeta(5, 3, "面向对象体系", "面向对象", "3-4分", "5面向对象"),
    6: ChapterMeta(6, 3, "面向对象体系", "UML", "3-4分", "6UML"),
    7: ChapterMeta(7, 3, "面向对象体系", "设计模式", "固定4分", "7设计模式"),
    8: ChapterMeta(8, 4, "系统工程大头", "操作系统", "固定6分", "8操作系统"),
    9: ChapterMeta(9, 4, "系统工程大头", "结构化开发", "3-4分", "9结构化开发"),
    10: ChapterMeta(10, 4, "系统工程大头", "软件工程", "10分左右", "10软件工程"),
    11: ChapterMeta(11, 5, "网安与收官", "信息安全", "5分左右", "11信息安全"),
    12: ChapterMeta(12, 5, "网安与收官", "计算机网络", "固定5分", "12计算机网络"),
    13: ChapterMeta(13, 5, "网安与收官", "数据结构", "5分左右", "13数据结构"),
    14: ChapterMeta(14, 5, "网安与收官", "算法", "4-5分", "14算法"),
    15: ChapterMeta(
        15, 5, "网安与收官", "计算机专业英语", "固定5分", "15计算机专业英语", is_vocab_only=True
    ),
}

P0_CHAPTER_IDS: tuple[int, ...] = (4, 10, 15)


@dataclass(frozen=True)
class ChapterSourceFiles:
    """Resolved read-only source PDF paths for a single chapter."""

    meta: ChapterMeta
    chapter_dir: Path
    note_pdf: Path | None
    questions_pdf: Path | None
    analysis_pdf: Path | None


@dataclass(frozen=True)
class ETLSettings:
    """Runtime settings loaded from environment / .env."""

    raw_data_dir: Path
    processed_data_dir: Path
    cdn_base_url: str = "https://cdn.example.com/rk"
    global_version: str = "2026.05.1"
    chapter_version: int = 1
    min_client_version: str = "1.0.0"
    vlm_api_base: str | None = None
    vlm_api_key: str | None = None
    vlm_model: str | None = None

    @property
    def assets_dir(self) -> Path:
        return self.processed_data_dir / "assets"

    @property
    def chapters_dir(self) -> Path:
        return self.processed_data_dir / "chapters"

    @property
    def packs_dir(self) -> Path:
        return self.processed_data_dir / "packs"

    @property
    def reports_dir(self) -> Path:
        return self.processed_data_dir / "reports"

    @property
    def cache_dir(self) -> Path:
        return self.processed_data_dir / "cache"


def load_settings(
    *,
    raw_dir_override: Path | None = None,
    out_dir_override: Path | None = None,
    global_version_override: str | None = None,
    chapter_version_override: int | None = None,
) -> ETLSettings:
    """Load ETL settings from repo-root or etl/.env with CLI overrides."""
    # Search upward for repo root .env and etl/.env without overriding explicit env vars
    cwd = Path.cwd()
    for candidate in (cwd / ".env", cwd.parent / ".env", cwd / "etl" / ".env"):
        if candidate.is_file():
            load_dotenv(candidate, override=False)

    raw_dir = raw_dir_override or Path(
        os.getenv("RAW_DATA_DIR", "/Users/recholee/Documents/GitHub/ruankao")
    )
    out_dir = out_dir_override or Path(os.getenv("PROCESSED_DATA_DIR", "./data/processed"))
    if not out_dir.is_absolute():
        # Anchor relative output path to repository root when invoked from etl/
        repo_root = cwd.parent if cwd.name == "etl" and (cwd.parent / "AGENTS.md").exists() else cwd
        out_dir = (repo_root / out_dir).resolve()

    return ETLSettings(
        raw_data_dir=raw_dir.expanduser().resolve(),
        processed_data_dir=out_dir,
        cdn_base_url=os.getenv("CDN_BASE_URL", "https://cdn.example.com/rk").rstrip("/"),
        global_version=global_version_override or os.getenv("PACK_GLOBAL_VERSION", "2026.05.1"),
        chapter_version=chapter_version_override or int(os.getenv("PACK_CHAPTER_VERSION", "1")),
        min_client_version=os.getenv("MIN_CLIENT_VERSION", "1.0.0"),
        vlm_api_base=os.getenv("VLM_API_BASE") or None,
        vlm_api_key=os.getenv("VLM_API_KEY") or None,
        vlm_model=os.getenv("VLM_MODEL") or None,
    )


def resolve_chapter_sources(raw_data_dir: Path, chapter_id: int) -> ChapterSourceFiles:
    """Locate the read-only PDFs for a chapter while handling filename quirks."""
    if chapter_id not in CHAPTER_REGISTRY:
        raise ValueError(f"Unsupported chapter_id={chapter_id}; expected 1..15.")
    meta = CHAPTER_REGISTRY[chapter_id]

    if not raw_data_dir.is_dir():
        raise FileNotFoundError(f"RAW_DATA_DIR does not exist: {raw_data_dir}")

    matched_dir: Path | None = None
    for entry in sorted(raw_data_dir.iterdir()):
        if entry.is_dir() and entry.name.startswith(meta.dir_prefix):
            matched_dir = entry
            break
    if matched_dir is None:
        raise FileNotFoundError(
            f"Could not find directory starting with '{meta.dir_prefix}' in {raw_data_dir}"
        )

    pdfs = sorted(matched_dir.glob("*.pdf"))
    note_pdf: Path | None = None
    questions_pdf: Path | None = None
    analysis_pdf: Path | None = None

    for pdf in pdfs:
        stem = pdf.stem
        if "真题解析" in stem:
            analysis_pdf = pdf
        elif "真题" in stem:
            questions_pdf = pdf
        else:
            note_pdf = pdf

    return ChapterSourceFiles(
        meta=meta,
        chapter_dir=matched_dir,
        note_pdf=note_pdf,
        questions_pdf=questions_pdf,
        analysis_pdf=analysis_pdf,
    )
