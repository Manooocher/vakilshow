"""Slice 5: content can be erased (retention or the person's deletion); access log for cases,
tickets and offline copies; erasure records; retention runs; offline copies; the real send
time of protected messages.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")
# Columns that become NULL when their content is erased.
ERASABLE = (
    ("service_requests", "answers_enc"),
    ("information_requests", "question_enc"),
    ("quotes", "scope_enc"),
    ("payments", "reference_enc"),
    ("support_messages", "body_enc"),
)


def _created(name: str) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=NOW)


def _staff_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["staff_id"],
        ["staff_members.id"],
        name=op.f(f"fk_{table}_staff_id_staff_members"),
        ondelete="RESTRICT",
    )


def upgrade() -> None:
    op.alter_column("users", "telegram_user_id", nullable=True)
    op.add_column("users", sa.Column("erased_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "service_requests", sa.Column("erased_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "support_tickets", sa.Column("erased_at", sa.DateTime(timezone=True), nullable=True)
    )
    for table, column in ERASABLE:
        op.alter_column(table, column, nullable=True)

    # F13: the send time, so the 48-hour limit does not move with retries. Rows from before
    # were scheduled 24 hours after sending.
    op.add_column(
        "pending_message_deletions",
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("UPDATE pending_message_deletions SET sent_at = delete_due_at - interval '24 hours'")
    op.alter_column("pending_message_deletions", "sent_at", nullable=False)

    op.create_table(
        "access_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("actor", sa.String(16), nullable=False),
        sa.Column("staff_id", sa.BigInteger(), nullable=True),
        sa.Column("target_type", sa.String(16), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("result", sa.String(16), nullable=False, server_default="shown"),
        _created("occurred_at"),
        sa.CheckConstraint(
            "actor IN ('staff', 'bot', 'server')", name=op.f("ck_access_logs_actor")
        ),
        sa.CheckConstraint(
            "(actor = 'staff') = (staff_id IS NOT NULL)", name=op.f("ck_access_logs_staff_actor")
        ),
        sa.CheckConstraint(
            "target_type IN ('request', 'ticket', 'offline_copy')",
            name=op.f("ck_access_logs_target_type"),
        ),
        sa.CheckConstraint("result IN ('shown', 'denied')", name=op.f("ck_access_logs_result")),
        _staff_fk("access_logs"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_access_logs")),
    )
    op.create_index("ix_access_logs_staff_id", "access_logs", ["staff_id"])
    op.create_index("ix_access_logs_target", "access_logs", ["target_type", "target_id"])

    op.create_table(
        "erasure_records",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(16), nullable=False),
        _created("erased_at"),
        sa.UniqueConstraint("kind", "target_id", name=op.f("uq_erasure_records_kind")),
        sa.CheckConstraint(
            "kind IN ('user', 'request', 'ticket', 'draft')", name=op.f("ck_erasure_records_kind")
        ),
        sa.CheckConstraint(
            "reason IN ('person', 'retention')", name=op.f("ck_erasure_records_reason")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erasure_records")),
    )

    op.create_table(
        "retention_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        *(
            sa.Column(name, sa.Integer(), nullable=False, server_default="0")
            for name in ("drafts", "requests", "tickets", "inputs", "files")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retention_runs")),
    )

    op.create_table(
        "offline_copies",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("trigger", sa.String(16), nullable=False),
        sa.Column("staff_id", sa.BigInteger(), nullable=True),
        sa.Column("open_count", sa.Integer(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        _created("created_at"),
        sa.CheckConstraint(
            "trigger IN ('owner', 'daily', 'server')", name=op.f("ck_offline_copies_trigger")
        ),
        sa.CheckConstraint("status IN ('sent', 'failed')", name=op.f("ck_offline_copies_status")),
        _staff_fk("offline_copies"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_offline_copies")),
    )


def downgrade() -> None:
    # Erased content cannot come back. Before 0007 the columns were NOT NULL, so erased rows
    # get an empty blob that decrypts to nothing (it fails authentication and is shown as
    # unreadable); persons who deleted their data keep a placeholder Telegram id below zero.
    op.drop_table("offline_copies")
    op.drop_table("retention_runs")
    op.drop_table("erasure_records")
    op.drop_index("ix_access_logs_target", "access_logs")
    op.drop_index("ix_access_logs_staff_id", "access_logs")
    op.drop_table("access_logs")
    op.drop_column("pending_message_deletions", "sent_at")
    for table, column in ERASABLE:
        op.execute(f"UPDATE {table} SET {column} = ''::bytea WHERE {column} IS NULL")  # noqa: S608
        op.alter_column(table, column, nullable=False)
    op.drop_column("support_tickets", "erased_at")
    op.drop_column("service_requests", "erased_at")
    op.execute("UPDATE users SET telegram_user_id = -id WHERE telegram_user_id IS NULL")
    op.drop_column("users", "erased_at")
    op.alter_column("users", "telegram_user_id", nullable=False)
