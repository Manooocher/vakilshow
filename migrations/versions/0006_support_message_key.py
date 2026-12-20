"""A support message is sent once per draft: support_messages.idempotency_key (verifier
slice 4, F-1).

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("support_messages", sa.Column("idempotency_key", sa.String(64)))
    # Messages from before this migration have no draft id; their own id keeps them unique.
    op.execute("UPDATE support_messages SET idempotency_key = 'legacy:' || id")
    op.alter_column("support_messages", "idempotency_key", nullable=False)
    op.create_unique_constraint(
        op.f("uq_support_messages_idempotency_key"), "support_messages", ["idempotency_key"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("uq_support_messages_idempotency_key"), "support_messages")
    op.drop_column("support_messages", "idempotency_key")
