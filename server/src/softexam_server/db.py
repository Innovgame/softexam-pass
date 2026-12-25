"""Dual-dialect SQLAlchemy 2.0 database layer (PostgreSQL 16 pgvector + local SQLite)."""

from __future__ import annotations

import json
from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, Text, create_engine, event, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import JSON, BigInteger, Integer, TypeDecorator

from softexam_server.config import CHAPTER_REGISTRY, ServerSettings, get_settings

try:
    from pgvector.sqlalchemy import Vector as PgVectorType
except Exception:  # pragma: no cover - fallback when pgvector driver is absent
    PgVectorType = None  # type: ignore[assignment]


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


# Portable column types supporting both PostgreSQL 16 (JSONB / BIGINT) and SQLite (JSON / INTEGER)
JSONBCompat = JSON().with_variant(postgresql.JSONB(astext_type=Text()), "postgresql")
BigIntPK = BigInteger().with_variant(Integer(), "sqlite")


class EmbeddingVector(TypeDecorator[list[float] | None]):
    """Cross-dialect vector column: PG16 `VECTOR(dim)` on PostgreSQL, JSON text on SQLite."""

    impl = Text
    cache_ok = True

    def __init__(self, dim: int = 1024) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql" and PgVectorType is not None:
            return dialect.type_descriptor(PgVectorType(self.dim))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: list[float] | None, dialect: Any) -> Any:
        if value is None:
            return None
        if dialect.name == "postgresql" and PgVectorType is not None:
            return [float(x) for x in value]
        return json.dumps([round(float(x), 6) for x in value], separators=(",", ":"))

    def process_result_value(self, value: Any, dialect: Any) -> list[float] | None:
        if value is None:
            return None
        if isinstance(value, list):
            return [float(x) for x in value]
        if isinstance(value, str):
            parsed = json.loads(value)
            return [float(x) for x in parsed]
        # pgvector numpy array or sequence
        return [float(x) for x in value]


def create_db_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy Engine for PostgreSQL or SQLite."""
    connect_args: dict[str, Any] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    engine = create_engine(
        database_url,
        future=True,
        pool_pre_ping=True,
        connect_args=connect_args,
    )

    if database_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_database(engine: Engine) -> int:
    """Create schema (with PG extensions/indexes if PostgreSQL) and seed 1..15 chapters."""
    from softexam_server import models  # noqa: F401 - register models on Base.metadata

    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))

    Base.metadata.create_all(bind=engine)

    # Idempotent lightweight schema upgrades for pre-existing local SQLite or PG databases
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            sq_cols = {
                row[1] for row in conn.execute(text("PRAGMA table_info(subscribe_quotas)")).all()
            }
            if "last_sent_at" not in sq_cols:
                conn.execute(text("ALTER TABLE subscribe_quotas ADD COLUMN last_sent_at DATETIME"))
            fb_cols = {
                row[1] for row in conn.execute(text("PRAGMA table_info(feedback_reports)")).all()
            }
            if "resolution_note" not in fb_cols:
                conn.execute(text("ALTER TABLE feedback_reports ADD COLUMN resolution_note TEXT"))

    if engine.dialect.name == "postgresql":
        # Ensure PG16 HNSW + GIN + tsvector indexes & Step 4 columns exist when initialized directly
        with engine.begin() as conn:
            conn.execute(
                text(
                    "ALTER TABLE subscribe_quotas "
                    "ADD COLUMN IF NOT EXISTS last_sent_at TIMESTAMPTZ"
                )
            )
            conn.execute(
                text(
                    "ALTER TABLE feedback_reports "
                    "ADD COLUMN IF NOT EXISTS resolution_note TEXT"
                )
            )
            conn.execute(
                text(
                    "ALTER TABLE knowledge_chunks "
                    "ADD COLUMN IF NOT EXISTS tsv TSVECTOR "
                    "GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED"
                )
            )
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_chunks_vec "
                    "ON knowledge_chunks USING hnsw (embedding vector_cosine_ops)"
                )
            )
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_chunks_tsv "
                    "ON knowledge_chunks USING gin (tsv)"
                )
            )
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_chunks_content_trgm "
                    "ON knowledge_chunks USING gin (content gin_trgm_ops)"
                )
            )

    # Seed the locked 1..15 chapters idempotently
    session_factory = create_session_factory(engine)
    seeded = 0
    with session_factory() as session:
        for cid, meta in CHAPTER_REGISTRY.items():
            existing = session.get(models.Chapter, cid)
            if existing is None:
                session.add(
                    models.Chapter(
                        id=meta.chapter_id,
                        stage_no=meta.stage_no,
                        stage_name=meta.stage_name,
                        name=meta.name,
                        score_label=meta.score_label,
                        pack_version=1,
                    )
                )
                seeded += 1
            else:
                existing.stage_no = meta.stage_no
                existing.stage_name = meta.stage_name
                existing.name = meta.name
                existing.score_label = meta.score_label
        session.commit()
    return seeded


class DatabaseManager:
    """Holds engine + session factory for an app instance or CLI invocation."""

    def __init__(self, settings: ServerSettings | None = None) -> None:
        self.settings = settings or get_settings()
        self.engine = create_db_engine(self.settings.resolved_database_url)
        self.SessionLocal = create_session_factory(self.engine)

    def get_session(self) -> Generator[Session, None, None]:
        session = self.SessionLocal()
        try:
            yield session
        finally:
            session.close()

    def dispose(self) -> None:
        self.engine.dispose()
