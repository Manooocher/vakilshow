"""Slice 4: agreements, payments, deliveries, support tickets and messages; attachment
parents and the 'pending' status; new input kinds; a verified licence keeps its facts.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")

OLD_KINDS = "'question', 'quote', 'search', 'answer', 'phone'"
NEW_KINDS = (
    OLD_KINDS + ", 'agreement', 'payment', 'delivery', 'ticket', 'ticket_reply', 'ticket_answer'"
)

# Only an active OWNER can mark a licence verified (0003), and while it stays verified its
# facts do not change: a new date or another lawyer needs a new licence and a new
# verification (verifier F6). Revoking (verified -> revoked) is still a plain update.
LICENCE_VERIFIER_V2 = """
CREATE OR REPLACE FUNCTION provider_licences_verifier() RETURNS trigger AS $$
BEGIN
  IF NEW.status = 'verified' AND (
       TG_OP = 'INSERT' OR OLD.status <> 'verified'
       OR OLD.verified_by IS DISTINCT FROM NEW.verified_by
     ) AND NOT EXISTS (
       SELECT 1 FROM staff_members s
       WHERE s.id = NEW.verified_by AND s.role = 'OWNER' AND s.is_active
     ) THEN
    RAISE EXCEPTION 'only an active OWNER verifies a licence'
      USING ERRCODE = 'check_violation';
  END IF;
  IF TG_OP = 'UPDATE' AND OLD.status = 'verified' AND NEW.status = 'verified' AND (
       NEW.provider_id IS DISTINCT FROM OLD.provider_id
       OR NEW.licence_number IS DISTINCT FROM OLD.licence_number
       OR NEW.issuing_body IS DISTINCT FROM OLD.issuing_body
       OR NEW.valid_until IS DISTINCT FROM OLD.valid_until
     ) THEN
    RAISE EXCEPTION 'a verified licence does not change; add a new licence'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END
$$ LANGUAGE plpgsql;
"""

LICENCE_VERIFIER_V1 = """
CREATE OR REPLACE FUNCTION provider_licences_verifier() RETURNS trigger AS $$
BEGIN
  IF NEW.status = 'verified' AND (
       TG_OP = 'INSERT' OR OLD.status <> 'verified'
       OR OLD.verified_by IS DISTINCT FROM NEW.verified_by
     ) AND NOT EXISTS (
       SELECT 1 FROM staff_members s
       WHERE s.id = NEW.verified_by AND s.role = 'OWNER' AND s.is_active
     ) THEN
    RAISE EXCEPTION 'only an active OWNER verifies a licence'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END
$$ LANGUAGE plpgsql;
"""


def _created(name: str = "created_at") -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=NOW)


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}", ondelete="RESTRICT"
    )


def _pk(table: str) -> sa.PrimaryKeyConstraint:
    return sa.PrimaryKeyConstraint("id", name=f"pk_{table}")


def upgrade() -> None:
    op.create_table(
        "agreements",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("request_id", sa.BigInteger(), nullable=False),
        sa.Column("quote_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="signed"),
        sa.Column("signed_on", sa.Date(), nullable=False),
        sa.Column("payment_first", sa.Boolean(), nullable=False),
        sa.Column("recorded_by", sa.BigInteger(), nullable=False),
        _created("recorded_at"),
        sa.CheckConstraint("status IN ('signed', 'cancelled')", name="ck_agreements_status"),
        _fk("agreements", "request_id", "service_requests"),
        _fk("agreements", "quote_id", "quotes"),
        _fk("agreements", "recorded_by", "staff_members"),
        sa.UniqueConstraint("request_id", name="uq_agreements_request_id"),
        _pk("agreements"),
    )

    op.create_table(
        "payments",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("request_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="verified"),
        sa.Column("reference_enc", sa.LargeBinary(), nullable=False),
        sa.Column("verified_by", sa.BigInteger(), nullable=False),
        _created("verified_at"),
        sa.CheckConstraint("status IN ('verified', 'cancelled')", name="ck_payments_status"),
        _fk("payments", "request_id", "service_requests"),
        _fk("payments", "verified_by", "staff_members"),
        _pk("payments"),
    )
    op.create_index("ix_payments_request_id", "payments", ["request_id"])
    op.create_index(
        "uq_payments_verified",
        "payments",
        ["request_id"],
        unique=True,
        postgresql_where=sa.text("status = 'verified'"),
    )

    op.create_table(
        "deliveries",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("request_id", sa.BigInteger(), nullable=False),
        sa.Column("note_enc", sa.LargeBinary(), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        _created(),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        _fk("deliveries", "request_id", "service_requests"),
        _fk("deliveries", "created_by", "staff_members"),
        sa.UniqueConstraint("request_id", name="uq_deliveries_request_id"),
        _pk("deliveries"),
    )

    op.create_table(
        "support_tickets",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("ticket_code", sa.String(16), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("request_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("assigned_staff_id", sa.BigInteger(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        _created(),
        _created("updated_at"),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('draft', 'open', 'answered', 'closed')", name="ck_support_tickets_status"
        ),
        sa.CheckConstraint(
            "category IN ('request', 'bot', 'privacy', 'other')",
            name="ck_support_tickets_category",
        ),
        sa.CheckConstraint(
            "request_id IS NULL OR category = 'request'",
            name="ck_support_tickets_request_category",
        ),
        _fk("support_tickets", "user_id", "users"),
        _fk("support_tickets", "request_id", "service_requests"),
        _fk("support_tickets", "assigned_staff_id", "staff_members"),
        sa.UniqueConstraint("ticket_code", name="uq_support_tickets_ticket_code"),
        _pk("support_tickets"),
    )
    op.create_index("ix_support_tickets_user_id", "support_tickets", ["user_id"])
    op.create_index("ix_support_tickets_request_id", "support_tickets", ["request_id"])
    op.create_index(
        "ix_support_tickets_assigned_staff_id", "support_tickets", ["assigned_staff_id"]
    )
    op.create_index(
        "uq_support_tickets_draft",
        "support_tickets",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'draft'"),
    )

    op.create_table(
        "support_messages",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("ticket_id", sa.BigInteger(), nullable=False),
        sa.Column("sender_type", sa.String(16), nullable=False),
        sa.Column("sender_staff_id", sa.BigInteger(), nullable=True),
        sa.Column("body_enc", sa.LargeBinary(), nullable=False),
        _created(),
        sa.CheckConstraint(
            "sender_type IN ('customer', 'staff')", name="ck_support_messages_sender_type"
        ),
        sa.CheckConstraint(
            "(sender_type = 'staff') = (sender_staff_id IS NOT NULL)",
            name="ck_support_messages_staff_sender",
        ),
        _fk("support_messages", "ticket_id", "support_tickets"),
        _fk("support_messages", "sender_staff_id", "staff_members"),
        _pk("support_messages"),
    )
    op.create_index("ix_support_messages_ticket_id", "support_messages", ["ticket_id"])

    # Attachments: new parents and the 'pending' status.
    op.add_column("attachments", sa.Column("delivery_id", sa.BigInteger(), nullable=True))
    op.add_column("attachments", sa.Column("ticket_id", sa.BigInteger(), nullable=True))
    op.add_column("attachments", sa.Column("support_message_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        "fk_attachments_delivery_id_deliveries",
        "attachments",
        "deliveries",
        ["delivery_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_attachments_ticket_id_support_tickets",
        "attachments",
        "support_tickets",
        ["ticket_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_attachments_support_message_id_support_messages",
        "attachments",
        "support_messages",
        ["support_message_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_attachments_delivery_id", "attachments", ["delivery_id"])
    op.create_index("ix_attachments_ticket_id", "attachments", ["ticket_id"])
    op.create_index("ix_attachments_support_message_id", "attachments", ["support_message_id"])
    op.create_unique_constraint(
        "uq_attachments_ticket_id", "attachments", ["ticket_id", "telegram_file_unique_id"]
    )
    # 0002 created these through create_table, which applied the naming convention to a full
    # name: the constraints are called ck_<table>_ck_<table>_<name> in the database.
    op.drop_constraint(op.f("ck_attachments_ck_attachments_one_parent"), "attachments")
    op.create_check_constraint(
        "one_parent", "attachments", "num_nonnulls(draft_id, request_id, ticket_id) = 1"
    )
    op.create_check_constraint(
        "delivery_parent", "attachments", "delivery_id IS NULL OR request_id IS NOT NULL"
    )
    op.create_check_constraint(
        "message_parent", "attachments", "support_message_id IS NULL OR ticket_id IS NOT NULL"
    )
    op.drop_constraint(op.f("ck_attachments_ck_attachments_status"), "attachments")
    op.create_check_constraint(
        "status",
        "attachments",
        "status IN ('quarantine', 'pending', 'accepted', 'rejected', 'deleted')",
    )

    op.drop_constraint(op.f("ck_pending_inputs_ck_pending_inputs_kind"), "pending_inputs")
    op.create_check_constraint("kind", "pending_inputs", f"kind IN ({NEW_KINDS})")

    op.execute(LICENCE_VERIFIER_V2)


def downgrade() -> None:
    # Recreate the 0002/0003 constraints under their original (double-prefixed) names, so a
    # later upgrade finds them.
    op.execute(LICENCE_VERIFIER_V1)
    op.execute(
        "DELETE FROM pending_inputs WHERE kind IN "
        "('agreement', 'payment', 'delivery', 'ticket', 'ticket_reply', 'ticket_answer')"
    )
    op.drop_constraint(op.f("ck_pending_inputs_kind"), "pending_inputs")
    op.create_check_constraint(
        op.f("ck_pending_inputs_ck_pending_inputs_kind"), "pending_inputs", f"kind IN ({OLD_KINDS})"
    )

    # Going back loses slice 4 data: ticket files go (their encrypted files stay on disk
    # until slice 5 cleanup) and unsent files become 'quarantine'.
    op.execute(
        "DELETE FROM document_access_logs WHERE attachment_id IN "
        "(SELECT id FROM attachments WHERE ticket_id IS NOT NULL)"
    )
    op.execute("DELETE FROM attachments WHERE ticket_id IS NOT NULL")
    op.execute("UPDATE attachments SET status = 'quarantine' WHERE status = 'pending'")
    # Result files would otherwise turn into the customer's own documents on the request.
    op.execute("UPDATE attachments SET status = 'quarantine' WHERE delivery_id IS NOT NULL")
    op.execute("UPDATE attachments SET delivery_id = NULL")
    # Slice 3 code does not know the slice 4 templates and would retry them without end
    # (verifier slice 4, F-12).
    op.execute(
        "UPDATE notifications SET status = 'failed', last_error = 'downgraded'"
        " WHERE status = 'pending' AND template_key IN ("
        "'agreement_recorded', 'payment_recorded', 'result_delivered', 'request_closed',"
        " 'office_stopped', 'request_cancelled_staff', 'ticket_new',"
        " 'ticket_customer_replied', 'ticket_referred', 'support_reply', 'support_closed',"
        " 'licence_expiring', 'bot_was_down')"
    )
    op.drop_constraint(op.f("ck_attachments_status"), "attachments")
    op.create_check_constraint(
        op.f("ck_attachments_ck_attachments_status"),
        "attachments",
        "status IN ('quarantine', 'accepted', 'rejected', 'deleted')",
    )
    op.drop_constraint(op.f("ck_attachments_message_parent"), "attachments")
    op.drop_constraint(op.f("ck_attachments_delivery_parent"), "attachments")
    op.drop_constraint(op.f("ck_attachments_one_parent"), "attachments")
    op.create_check_constraint(
        op.f("ck_attachments_ck_attachments_one_parent"),
        "attachments",
        "(draft_id IS NULL) <> (request_id IS NULL)",
    )
    op.drop_constraint("uq_attachments_ticket_id", "attachments")
    op.drop_index("ix_attachments_support_message_id", "attachments")
    op.drop_index("ix_attachments_ticket_id", "attachments")
    op.drop_index("ix_attachments_delivery_id", "attachments")
    op.drop_constraint("fk_attachments_support_message_id_support_messages", "attachments")
    op.drop_constraint("fk_attachments_ticket_id_support_tickets", "attachments")
    op.drop_constraint("fk_attachments_delivery_id_deliveries", "attachments")
    op.drop_column("attachments", "support_message_id")
    op.drop_column("attachments", "ticket_id")
    op.drop_column("attachments", "delivery_id")

    op.drop_table("support_messages")
    op.drop_table("support_tickets")
    op.drop_table("deliveries")
    op.drop_table("payments")
    op.drop_table("agreements")
