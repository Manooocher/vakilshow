"""Slice 6: backup runs (file, checksum, contents, restore test result).

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "backup_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="running"),
        sa.Column("reason", sa.String(16), nullable=True),
        sa.Column("file_name", sa.String(64), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("sha256", sa.String(64), nullable=True),
        sa.Column("records", sa.BigInteger(), nullable=True),
        sa.Column("files", sa.Integer(), nullable=True),
        sa.Column("file_deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("restore_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("restore_ok", sa.Boolean(), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'ok', 'failed')", name=op.f("ck_backup_runs_status")
        ),
        sa.CheckConstraint(
            "reason IS NULL OR reason IN ('key', 'dump', 'files', 'space', 'other')",
            name=op.f("ck_backup_runs_reason"),
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (reason IS NOT NULL)", name=op.f("ck_backup_runs_failed_reason")
        ),
        sa.CheckConstraint(
            "status <> 'ok' OR (file_name IS NOT NULL AND sha256 IS NOT NULL"
            " AND size_bytes IS NOT NULL AND finished_at IS NOT NULL)",
            name=op.f("ck_backup_runs_ok_complete"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_backup_runs")),
        sa.UniqueConstraint("file_name", name=op.f("uq_backup_runs_file_name")),
    )
    op.create_index(
        "uq_backup_runs_one_running",
        "backup_runs",
        ["status"],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
    )


def downgrade() -> None:
    op.drop_index("uq_backup_runs_one_running", "backup_runs")
    op.drop_table("backup_runs")
