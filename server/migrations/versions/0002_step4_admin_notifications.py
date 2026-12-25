"""Step 4 schema additions: user_notifications, subscribe_quotas.last_sent_at, feedback_reports.resolution_note.

Revision ID: 0002_step4_admin_notifications
Revises: 0001_initial_schema
Create Date: 2026-12-25 13:00:00
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_step4_admin_notifications"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "user_notifications" not in existing_tables:
        op.create_table(
            "user_notifications",
            sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("notif_type", sa.String(32), nullable=False, server_default="errata_resolved"),
            sa.Column("title", sa.String(128), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("question_uid", sa.String(64), nullable=True),
            sa.Column("feedback_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=True),
            sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "idx_user_notif_user_read",
            "user_notifications",
            ["user_id", "is_read", "created_at"],
        )

    sq_cols = {c["name"] for c in inspector.get_columns("subscribe_quotas")}
    if "last_sent_at" not in sq_cols:
        op.add_column("subscribe_quotas", sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True))

    fb_cols = {c["name"] for c in inspector.get_columns("feedback_reports")}
    if "resolution_note" not in fb_cols:
        op.add_column("feedback_reports", sa.Column("resolution_note", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_index("idx_user_notif_user_read", table_name="user_notifications")
    op.drop_table("user_notifications")
    op.drop_column("subscribe_quotas", "last_sent_at")
    op.drop_column("feedback_reports", "resolution_note")
