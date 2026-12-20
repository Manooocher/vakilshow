"""Slice 3: staff, invites, licence verification and service gate, information requests,
quotes, contact details, inputs, notifications, document access log, message deletions, audit.

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")
PETITION = "تنظیم دادخواست"

# AC-26. A service becomes active (inserted active, switched on, or moved to another
# lawyer while active) only if its lawyer is an active ADMIN with a licence that an OWNER
# verified and that is valid today in Tehran. Editing an already active service is allowed.
SERVICE_GATE = """
CREATE FUNCTION services_activation_gate() RETURNS trigger AS $$
BEGIN
  IF NEW.is_active AND (
       TG_OP = 'INSERT' OR NOT OLD.is_active OR NEW.provider_id IS DISTINCT FROM OLD.provider_id
     ) AND NOT EXISTS (
       SELECT 1
       FROM providers p
       JOIN staff_members s ON s.id = p.staff_member_id
       JOIN provider_licences l ON l.provider_id = p.id
       WHERE p.id = NEW.provider_id
         AND s.is_active AND s.role = 'ADMIN'
         AND l.status = 'verified' AND l.verified_by IS NOT NULL
         AND l.valid_until >= (now() AT TIME ZONE 'Asia/Tehran')::date
     ) THEN
    RAISE EXCEPTION 'service % needs a lawyer with a verified, valid licence', NEW.code
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END
$$ LANGUAGE plpgsql;
"""

# Only an active OWNER can mark a licence verified.
LICENCE_VERIFIER = """
CREATE FUNCTION provider_licences_verifier() RETURNS trigger AS $$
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


def _fk(table: str, column: str, target: str, ondelete: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}", ondelete=ondelete
    )


def _pk(table: str) -> sa.PrimaryKeyConstraint:
    return sa.PrimaryKeyConstraint("id", name=f"pk_{table}")


def upgrade() -> None:
    op.create_table(
        "staff_members",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        _created(),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "role IN ('OWNER', 'ADMIN', 'OPERATOR', 'CONTENT_EDITOR')",
            name="ck_staff_members_role",
        ),
        _fk("staff_members", "user_id", "users", "RESTRICT"),
        _fk("staff_members", "created_by", "staff_members", "RESTRICT"),
        sa.UniqueConstraint("user_id", name="uq_staff_members_user_id"),
        _pk("staff_members"),
    )
    op.create_index(
        "uq_staff_members_active_owner",
        "staff_members",
        ["role"],
        unique=True,
        postgresql_where=sa.text("role = 'OWNER' AND is_active"),
    )

    op.add_column("providers", sa.Column("staff_member_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        "fk_providers_staff_member_id_staff_members",
        "providers",
        "staff_members",
        ["staff_member_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint("uq_providers_staff_member_id", "providers", ["staff_member_id"])

    # Development data from slice 2: the sample licence was "verified" by nobody. It becomes
    # pending, and every service is switched off until an OWNER verifies and activates it.
    op.execute(
        "UPDATE provider_licences SET status = 'pending', verified_at = NULL "
        "WHERE status = 'verified' AND verified_by IS NULL"
    )
    op.execute("UPDATE services SET is_active = false WHERE is_active")
    op.create_foreign_key(
        "fk_provider_licences_verified_by_staff_members",
        "provider_licences",
        "staff_members",
        ["verified_by"],
        ["id"],
        ondelete="RESTRICT",
    )
    # Short names: the naming convention adds the ck_<table>_ prefix.
    op.create_check_constraint(
        "verified_has_verifier",
        "provider_licences",
        "status <> 'verified' OR (verified_by IS NOT NULL AND verified_at IS NOT NULL)",
    )
    op.create_check_constraint(
        "no_petition_drafting",
        "services",
        f"title NOT LIKE '%{PETITION}%' AND description NOT LIKE '%{PETITION}%'",
    )

    op.create_table(
        "staff_invites",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("token_sha256", sa.String(64), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("provider_id", sa.BigInteger(), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        _created(),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_by_user_id", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "role IN ('ADMIN', 'OPERATOR', 'CONTENT_EDITOR')", name="ck_staff_invites_role"
        ),
        sa.CheckConstraint(
            "provider_id IS NULL OR role = 'ADMIN'", name="ck_staff_invites_lawyer_is_admin"
        ),
        _fk("staff_invites", "provider_id", "providers", "RESTRICT"),
        _fk("staff_invites", "created_by", "staff_members", "RESTRICT"),
        _fk("staff_invites", "used_by_user_id", "users", "RESTRICT"),
        sa.UniqueConstraint("token_sha256", name="uq_staff_invites_token_sha256"),
        _pk("staff_invites"),
    )

    op.create_table(
        "pending_inputs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("data_enc", sa.LargeBinary(), nullable=False),
        sa.Column("is_focused", sa.Boolean(), nullable=False, server_default="true"),
        _created("updated_at"),
        sa.CheckConstraint(
            "kind IN ('question', 'quote', 'search', 'answer', 'phone')",
            name="ck_pending_inputs_kind",
        ),
        _fk("pending_inputs", "user_id", "users", "CASCADE"),
        sa.UniqueConstraint("user_id", name="uq_pending_inputs_user_id"),
        _pk("pending_inputs"),
    )

    op.create_table(
        "information_requests",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("request_id", sa.BigInteger(), nullable=False),
        sa.Column("asked_by", sa.BigInteger(), nullable=False),
        sa.Column("question_enc", sa.LargeBinary(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("answer_enc", sa.LargeBinary(), nullable=True),
        _created("asked_at"),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('open', 'answered', 'cancelled')", name="ck_information_requests_status"
        ),
        _fk("information_requests", "request_id", "service_requests", "RESTRICT"),
        _fk("information_requests", "asked_by", "staff_members", "RESTRICT"),
        _pk("information_requests"),
    )
    op.create_index("ix_information_requests_request_id", "information_requests", ["request_id"])
    op.create_index(
        "uq_information_requests_open",
        "information_requests",
        ["request_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )

    op.add_column(
        "attachments", sa.Column("information_request_id", sa.BigInteger(), nullable=True)
    )
    op.create_foreign_key(
        "fk_attachments_information_request_id_information_requests",
        "attachments",
        "information_requests",
        ["information_request_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_attachments_information_request_id", "attachments", ["information_request_id"]
    )

    op.create_table(
        "quotes",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("request_id", sa.BigInteger(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="IRT"),
        sa.Column("scope_enc", sa.LargeBinary(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="sent"),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        _created(),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('sent', 'accepted', 'rejected', 'expired', 'withdrawn')",
            name="ck_quotes_status",
        ),
        sa.CheckConstraint("amount > 0", name="ck_quotes_amount_positive"),
        _fk("quotes", "request_id", "service_requests", "RESTRICT"),
        _fk("quotes", "created_by", "staff_members", "RESTRICT"),
        _pk("quotes"),
    )
    op.create_index("ix_quotes_request_id", "quotes", ["request_id"])
    op.create_index(
        "uq_quotes_open",
        "quotes",
        ["request_id"],
        unique=True,
        postgresql_where=sa.text("status = 'sent'"),
    )

    op.create_table(
        "contact_details",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("request_id", sa.BigInteger(), nullable=False),
        sa.Column("consent_record_id", sa.BigInteger(), nullable=False),
        sa.Column("phone_enc", sa.LargeBinary(), nullable=False),
        _created(),
        _fk("contact_details", "user_id", "users", "RESTRICT"),
        _fk("contact_details", "request_id", "service_requests", "RESTRICT"),
        _fk("contact_details", "consent_record_id", "consent_records", "RESTRICT"),
        sa.UniqueConstraint("request_id", name="uq_contact_details_request_id"),
        _pk("contact_details"),
    )
    op.create_index("ix_contact_details_user_id", "contact_details", ["user_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("recipient_user_id", sa.BigInteger(), nullable=False),
        sa.Column("request_id", sa.BigInteger(), nullable=True),
        sa.Column("template_key", sa.String(32), nullable=False),
        sa.Column("params", JSONB(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        _created("next_attempt_at"),
        sa.Column("last_error", sa.String(64), nullable=True),
        sa.Column("idempotency_key", sa.String(96), nullable=False),
        _created(),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'failed', 'undeliverable')",
            name="ck_notifications_status",
        ),
        _fk("notifications", "recipient_user_id", "users", "RESTRICT"),
        _fk("notifications", "request_id", "service_requests", "RESTRICT"),
        sa.UniqueConstraint("idempotency_key", name="uq_notifications_idempotency_key"),
        _pk("notifications"),
    )
    op.create_index("ix_notifications_recipient_user_id", "notifications", ["recipient_user_id"])
    op.create_index("ix_notifications_request_id", "notifications", ["request_id"])
    op.create_index(
        "ix_notifications_due",
        "notifications",
        ["next_attempt_at"],
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "document_access_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("attachment_id", sa.BigInteger(), nullable=False),
        sa.Column("staff_id", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.String(16), nullable=False, server_default="view"),
        sa.Column("result", sa.String(16), nullable=False),
        _created("occurred_at"),
        sa.CheckConstraint(
            "result IN ('sent', 'denied', 'failed')", name="ck_document_access_logs_result"
        ),
        _fk("document_access_logs", "attachment_id", "attachments", "RESTRICT"),
        _fk("document_access_logs", "staff_id", "staff_members", "RESTRICT"),
        _pk("document_access_logs"),
    )
    op.create_index(
        "ix_document_access_logs_attachment_id", "document_access_logs", ["attachment_id"]
    )
    op.create_index("ix_document_access_logs_staff_id", "document_access_logs", ["staff_id"])

    op.create_table(
        "pending_message_deletions",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("delete_due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result", sa.String(16), nullable=True),
        sa.UniqueConstraint("chat_id", "message_id", name="uq_pending_message_deletions_chat_id"),
        _pk("pending_message_deletions"),
    )
    op.create_index(
        "ix_pending_message_deletions_due",
        "pending_message_deletions",
        ["delete_due_at"],
        postgresql_where=sa.text("done_at IS NULL"),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("actor_type", sa.String(16), nullable=False),
        sa.Column("actor_staff_id", sa.BigInteger(), nullable=True),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("details", JSONB(), nullable=False, server_default="{}"),
        _created(),
        sa.CheckConstraint("actor_type IN ('staff', 'system')", name="ck_audit_logs_actor_type"),
        _fk("audit_logs", "actor_staff_id", "staff_members", "RESTRICT"),
        _pk("audit_logs"),
    )

    op.add_column(
        "request_status_events", sa.Column("actor_staff_id", sa.BigInteger(), nullable=True)
    )
    op.add_column("request_status_events", sa.Column("reason_code", sa.String(32), nullable=True))
    op.create_foreign_key(
        "fk_request_status_events_actor_staff_id_staff_members",
        "request_status_events",
        "staff_members",
        ["actor_staff_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    # asyncpg runs one command per call: each function, then its trigger.
    op.execute(SERVICE_GATE)
    op.execute(LICENCE_VERIFIER)
    op.execute(
        "CREATE TRIGGER services_activation_gate BEFORE INSERT OR UPDATE ON services "
        "FOR EACH ROW EXECUTE FUNCTION services_activation_gate()"
    )
    op.execute(
        "CREATE TRIGGER provider_licences_verifier BEFORE INSERT OR UPDATE ON provider_licences "
        "FOR EACH ROW EXECUTE FUNCTION provider_licences_verifier()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER provider_licences_verifier ON provider_licences")
    op.execute("DROP FUNCTION provider_licences_verifier()")
    op.execute("DROP TRIGGER services_activation_gate ON services")
    op.execute("DROP FUNCTION services_activation_gate()")
    op.drop_constraint(
        "fk_request_status_events_actor_staff_id_staff_members", "request_status_events"
    )
    op.drop_column("request_status_events", "reason_code")
    op.drop_column("request_status_events", "actor_staff_id")
    op.drop_table("audit_logs")
    op.drop_table("pending_message_deletions")
    op.drop_table("document_access_logs")
    op.drop_table("notifications")
    op.drop_table("contact_details")
    op.drop_table("quotes")
    op.drop_index("ix_attachments_information_request_id", "attachments")
    op.drop_constraint("fk_attachments_information_request_id_information_requests", "attachments")
    op.drop_column("attachments", "information_request_id")
    op.drop_table("information_requests")
    op.drop_table("pending_inputs")
    op.drop_table("staff_invites")
    op.drop_constraint(op.f("ck_services_no_petition_drafting"), "services")
    op.drop_constraint(op.f("ck_provider_licences_verified_has_verifier"), "provider_licences")
    op.drop_constraint("fk_provider_licences_verified_by_staff_members", "provider_licences")
    op.drop_constraint("uq_providers_staff_member_id", "providers")
    op.drop_constraint("fk_providers_staff_member_id_staff_members", "providers")
    op.drop_column("providers", "staff_member_id")
    op.drop_table("staff_members")
