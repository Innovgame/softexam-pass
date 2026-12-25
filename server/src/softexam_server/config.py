"""Runtime configuration, locked 1..15 chapter registry, and textbook chapter mapping."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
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


# Strictly locked to the 1->15 five-stage golden pass order (AGENTS.md Guardrail #2)
CHAPTER_REGISTRY: dict[int, ChapterMeta] = {
    1: ChapterMeta(1, 1, "底层地基", "计算机系统", "5-6分"),
    2: ChapterMeta(2, 1, "底层地基", "程序设计语言", "固定6分"),
    3: ChapterMeta(3, 2, "速拿高ROI", "知识产权", "2-3分"),
    4: ChapterMeta(4, 2, "速拿高ROI", "数据库", "固定6分"),
    5: ChapterMeta(5, 3, "面向对象体系", "面向对象", "3-4分"),
    6: ChapterMeta(6, 3, "面向对象体系", "UML", "3-4分"),
    7: ChapterMeta(7, 3, "面向对象体系", "设计模式", "固定4分"),
    8: ChapterMeta(8, 4, "系统工程大头", "操作系统", "固定6分"),
    9: ChapterMeta(9, 4, "系统工程大头", "结构化开发", "3-4分"),
    10: ChapterMeta(10, 4, "系统工程大头", "软件工程", "10分左右"),
    11: ChapterMeta(11, 5, "网安与收官", "信息安全", "5分左右"),
    12: ChapterMeta(12, 5, "网安与收官", "计算机网络", "固定5分"),
    13: ChapterMeta(13, 5, "网安与收官", "数据结构", "5分左右"),
    14: ChapterMeta(14, 5, "网安与收官", "算法", "4-5分"),
    15: ChapterMeta(15, 5, "网安与收官", "计算机专业英语", "固定5分"),
}

# Official Textbook (《软件设计师教程（第5版）》, 12 chapters) -> softexam-pass 1..15 chapter_id
TEXTBOOK_CHAPTER_MAP: dict[int, int] = {
    1: 1,   # 第1章 计算机系统知识 -> 1 计算机系统
    2: 2,   # 第2章 程序设计语言基础知识 -> 2 程序设计语言
    3: 13,  # 第3章 数据结构 -> 13 数据结构
    4: 8,   # 第4章 操作系统知识 -> 8 操作系统
    5: 10,  # 第5章 软件工程基础知识 -> 10 软件工程
    6: 9,   # 第6章 结构化开发方法 -> 9 结构化开发
    7: 5,   # 第7章 面向对象技术 -> 默认 5 面向对象 (7.2->6 UML, 7.3->7 设计模式)
    8: 14,  # 第8章 算法设计与分析 -> 14 算法
    9: 4,   # 第9章 数据库技术基础 -> 4 数据库
    10: 12, # 第10章 网络与信息安全基础知识 -> 默认 12 计算机网络 (10.5/10.6->11 信息安全)
    11: 3,  # 第11章 标准化和软件知识产权基础知识 -> 3 知识产权
    12: 9,  # 第12章 软件系统分析与设计 -> 按小节分流
}

# Section-level overrides for multi-domain textbook chapters
TEXTBOOK_SECTION_MAP: dict[str, int] = {
    "7.1": 5,   # 面向对象基础
    "7.2": 6,   # UML
    "7.3": 7,   # 设计模式
    "10.1": 12, # 网络概述
    "10.2": 12, # 网络互连硬件
    "10.3": 12, # 网络的协议与标准
    "10.4": 12, # Internet及应用
    "10.5": 11, # 信息安全基础知识
    "10.6": 11, # 网络安全概述
    "12.1": 9,  # 结构化分析与设计
    "12.2": 4,  # 数据库分析与设计
    "12.3": 5,  # 面向对象分析与设计
    "12.4": 14, # 算法分析与设计
    "12.5": 5,  # 面向对象的程序设计与实现
}


def resolve_textbook_chapter_id(
    tb_chapter_no: int, section_prefix: str | None = None
) -> int | None:
    """Map an official textbook chapter/section number to golden pass chapter_id (1..15)."""
    if section_prefix:
        for prefix, mapped in TEXTBOOK_SECTION_MAP.items():
            if section_prefix == prefix or section_prefix.startswith(f"{prefix}."):
                return mapped
    return TEXTBOOK_CHAPTER_MAP.get(tb_chapter_no)


def _find_repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "AGENTS.md").is_file():
            return parent
    return Path.cwd()


@dataclass(frozen=True)
class ServerSettings:
    """Strongly typed runtime configuration for FastAPI server and CLI."""

    database_url: str
    packs_dir: Path
    pack_public_base_url: str
    textbook_pdf_path: Path
    merged_notes_pdf_path: Path
    textbook_ocr_cache_dir: Path
    wx_appid: str
    wx_secret: str
    allow_dev_login: bool
    jwt_secret: str
    jwt_expire_hours: int
    canary_openids: frozenset[str]
    embedding_provider: str
    embedding_dim: int
    embedding_api_base: str
    embedding_api_key: str
    embedding_model: str
    llm_provider: str
    llm_api_base: str
    llm_api_key: str
    llm_model: str
    app_host: str
    app_port: int
    raw_data_dir: Path = Path("/Users/recholee/Documents/GitHub/ruankao")
    admin_api_key: str = "dev-admin-key-change-me"
    wx_subscribe_template_id: str = ""
    wx_miniprogram_state: str = "formal"

    @property
    def assets_dir(self) -> Path:
        return self.packs_dir.parent / "assets"

    @property
    def releases_dir(self) -> Path:
        return self.packs_dir / "releases"

    @property
    def resolved_database_url(self) -> str:
        """Resolve relative sqlite paths cleanly against the server directory."""
        if self.database_url.startswith("sqlite:///") and not self.database_url.startswith(
            "sqlite:////"
        ):
            rel = self.database_url.removeprefix("sqlite:///")
            if rel == ":memory:":
                return self.database_url
            server_dir = _find_repo_root() / "server"
            abs_path = (server_dir / rel).resolve()
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{abs_path}"
        return self.database_url

    @property
    def is_postgres(self) -> bool:
        return self.resolved_database_url.startswith("postgresql")


def _resolve_path(raw: str, base_dir: Path) -> Path:
    p = Path(raw).expanduser()
    if p.is_absolute():
        return p
    return (base_dir / p).resolve()


def load_settings(*, reload_env: bool = False) -> ServerSettings:
    """Load settings from server/.env, repo-root/.env, and process environment."""
    repo_root = _find_repo_root()
    server_dir = repo_root / "server"
    for candidate in (server_dir / ".env", repo_root / ".env"):
        if candidate.is_file():
            load_dotenv(candidate, override=reload_env)

    default_db = f"sqlite:///{(repo_root / 'data' / 'processed' / 'softexam_dev.db').resolve()}"
    raw_db = os.getenv("DATABASE_URL") or default_db

    packs_dir = _resolve_path(
        os.getenv("PACKS_DIR", str(repo_root / "data" / "processed" / "packs")),
        server_dir,
    )
    ocr_cache_dir = _resolve_path(
        os.getenv(
            "TEXTBOOK_OCR_CACHE_DIR",
            str(repo_root / "data" / "processed" / "ocr_cache_textbook"),
        ),
        server_dir,
    )
    textbook_pdf = _resolve_path(
        os.getenv(
            "TEXTBOOK_PDF_PATH",
            "/Users/recholee/Downloads/软件设计师教程（第5版）.pdf",
        ),
        server_dir,
    )
    notes_pdf = _resolve_path(
        os.getenv(
            "MERGED_NOTES_PDF_PATH",
            "/Users/recholee/Downloads/软件设计师笔记【合并有页码编号】.pdf",
        ),
        server_dir,
    )
    raw_data_dir = _resolve_path(
        os.getenv(
            "RAW_DATA_DIR",
            "/Users/recholee/Documents/GitHub/ruankao",
        ),
        server_dir,
    )

    canary_raw = os.getenv("CANARY_OPENIDS", "dev_openid_canary,test_canary_openid")
    canary_set = frozenset(x.strip() for x in canary_raw.split(",") if x.strip())

    return ServerSettings(
        database_url=raw_db,
        packs_dir=packs_dir,
        pack_public_base_url=os.getenv("PACK_PUBLIC_BASE_URL", "").rstrip("/"),
        textbook_pdf_path=textbook_pdf,
        merged_notes_pdf_path=notes_pdf,
        textbook_ocr_cache_dir=ocr_cache_dir,
        wx_appid=os.getenv("WX_APPID", "").strip(),
        wx_secret=os.getenv("WX_SECRET", "").strip(),
        allow_dev_login=os.getenv("ALLOW_DEV_LOGIN", "true").lower() in ("1", "true", "yes"),
        jwt_secret=os.getenv("JWT_SECRET", "dev-only-change-me-in-production-32bytes"),
        jwt_expire_hours=int(os.getenv("JWT_EXPIRE_HOURS", "720")),
        canary_openids=canary_set,
        embedding_provider=os.getenv("EMBEDDING_PROVIDER", "local").strip().lower(),
        embedding_dim=int(os.getenv("EMBEDDING_DIM", "1024")),
        embedding_api_base=os.getenv("EMBEDDING_API_BASE", "").strip().rstrip("/"),
        embedding_api_key=os.getenv("EMBEDDING_API_KEY", "").strip(),
        embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-v3").strip(),
        llm_provider=os.getenv("LLM_PROVIDER", "local").strip().lower(),
        llm_api_base=os.getenv("LLM_API_BASE", "").strip().rstrip("/"),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_model=os.getenv("LLM_MODEL", "qwen-plus").strip(),
        app_host=os.getenv("APP_HOST", "0.0.0.0"),
        app_port=int(os.getenv("APP_PORT", "8000")),
        raw_data_dir=raw_data_dir,
        admin_api_key=os.getenv("ADMIN_API_KEY", "dev-admin-key-change-me").strip(),
        wx_subscribe_template_id=os.getenv("WX_SUBSCRIBE_TEMPLATE_ID", "").strip(),
        wx_miniprogram_state=os.getenv("WX_MINIPROGRAM_STATE", "formal").strip() or "formal",
    )


@lru_cache(maxsize=1)
def get_settings() -> ServerSettings:
    """Cached settings accessor (call `get_settings.cache_clear()` in tests when env changes)."""
    return load_settings()
