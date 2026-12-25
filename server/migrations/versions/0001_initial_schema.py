"""Initial softexam-pass schema (PG16 pgvector/pg_trgm + SQLite compatible).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-25 12:00:00
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence, Union

from alembic import op

from softexam_server.db import Base
from softexam_server import models as _models  # noqa: F401

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        sql_path = Path(__file__).resolve().parent.parent / "sql" / "001_pg16_schema.sql"
        sql_text = sql_path.read_text(encoding="utf-8")
        # Execute statements individually so psycopg handles DDL cleanly
        for stmt in sql_text.split(";"):
            cleaned = stmt.strip()
            if cleaned and not cleaned.startswith("--"):
                op.execute(cleaned)
    else:
        Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
