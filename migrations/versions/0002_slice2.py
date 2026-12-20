"""Slice 2: providers, licences, services, drafts, requests, history, attachments, consent.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")
REQUEST_STATUSES = (
    "pending_review",
    "needs_information",
    "awaiting_customer_acceptance",
    "awaiting_agreement",
    "awaiting_payment",
    "in_progress",
    "delivered",
    "closed",
    "rejected",
    "cancelled",
    "quote_rejected",
    "quote_expired",
    "cancelled_by_office",
)


def _created() -> sa.Column[datetime]:
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW)


def _fk(table: str, column: str, target: str, ondelete: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}", ondelete=ondelete
    )


def upgrade() -> None:
    op.create_table(
        "providers",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("display_name", sa.String(128), nullable=False),
        sa.Column("is_sample", sa.Boolean(), nullable=False, server_default="false"),
        _created(),
        sa.PrimaryKeyConstraint("id", name="pk_providers"),
    )
    op.create_table(
        "provider_licences",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("provider_id", sa.BigInteger(), nullable=False),
        sa.Column("licence_number", sa.String(64), nullable=False),
        sa.Column("issuing_body", sa.String(128), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("verified_by", sa.BigInteger(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        _created(),
        sa.CheckConstraint(
            "status IN ('pending', 'verified', 'revoked')", name="ck_provider_licences_status"
        ),
        _fk("provider_licences", "provider_id", "providers", "RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_provider_licences"),
    )
    op.create_index("ix_provider_licences_provider_id", "provider_licences", ["provider_id"])
    op.create_table(
        "services",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("title", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("out_of_scope", sa.Text(), nullable=False),
        sa.Column("required_documents", sa.Text(), nullable=False),
        sa.Column("provider_id", sa.BigInteger(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_sample", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("form_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        _created(),
        sa.CheckConstraint(
            "NOT is_active OR provider_id IS NOT NULL", name="ck_services_active_has_provider"
        ),
        _fk("services", "provider_id", "providers", "RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_services"),
        sa.UniqueConstraint("code", name="uq_services_code"),
    )
    op.create_index("ix_services_provider_id", "services", ["provider_id"])
    op.create_table(
        "form_drafts",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("service_id", sa.BigInteger(), nullable=False),
        sa.Column("step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("answers_enc", sa.LargeBinary(), nullable=False),
        sa.Column("is_focused", sa.Boolean(), nullable=False, server_default="false"),
        _created(),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint("step BETWEEN 1 AND 6", name="ck_form_drafts_step"),
        _fk("form_drafts", "user_id", "users", "CASCADE"),
        _fk("form_drafts", "service_id", "services", "RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_form_drafts"),
        sa.UniqueConstraint("user_id", "service_id", name="uq_form_drafts_user_id"),
    )
    op.create_index("ix_form_drafts_service_id", "form_drafts", ["service_id"])
    statuses = ", ".join(f"'{s}'" for s in REQUEST_STATUSES)
    op.create_table(
        "service_requests",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("tracking_code", sa.String(16), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("service_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("form_version", sa.Integer(), nullable=False),
        sa.Column("answers_enc", sa.LargeBinary(), nullable=False),
        sa.Column("deadline_declared", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint(f"status IN ({statuses})", name="ck_service_requests_status"),
        _fk("service_requests", "user_id", "users", "RESTRICT"),
        _fk("service_requests", "service_id", "services", "RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_service_requests"),
        sa.UniqueConstraint("tracking_code", name="uq_service_requests_tracking_code"),
    )
    op.create_index("ix_service_requests_user_id", "service_requests", ["user_id"])
    op.create_index("ix_service_requests_service_id", "service_requests", ["service_id"])
    op.create_table(
        "request_status_events",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("request_id", sa.BigInteger(), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("actor_type", sa.String(16), nullable=False),
        sa.Column("reason_enc", sa.LargeBinary(), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        _created(),
        sa.CheckConstraint(
            "actor_type IN ('customer', 'staff', 'system')",
            name="ck_request_status_events_actor_type",
        ),
        _fk("request_status_events", "request_id", "service_requests", "RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_request_status_events"),
        sa.UniqueConstraint("idempotency_key", name="uq_request_status_events_idempotency_key"),
    )
    op.create_index("ix_request_status_events_request_id", "request_status_events", ["request_id"])
    op.create_table(
        "attachments",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("draft_id", sa.BigInteger(), nullable=True),
        sa.Column("request_id", sa.BigInteger(), nullable=True),
        sa.Column("owner_user_id", sa.BigInteger(), nullable=False),
        sa.Column("uploaded_by", sa.String(16), nullable=False),
        sa.Column("storage_key", sa.String(64), nullable=False),
        sa.Column("original_name_enc", sa.LargeBinary(), nullable=True),
        sa.Column("mime_type", sa.String(32), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_ciphertext", sa.String(64), nullable=False),
        sa.Column("telegram_file_unique_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="accepted"),
        _created(),
        sa.CheckConstraint(
            "(draft_id IS NULL) <> (request_id IS NULL)", name="ck_attachments_one_parent"
        ),
        sa.CheckConstraint(
            "uploaded_by IN ('customer', 'staff')", name="ck_attachments_uploaded_by"
        ),
        sa.CheckConstraint(
            "status IN ('quarantine', 'accepted', 'rejected', 'deleted')",
            name="ck_attachments_status",
        ),
        sa.CheckConstraint(
            "mime_type IN ('application/pdf', 'image/jpeg', 'image/png')",
            name="ck_attachments_mime_type",
        ),
        sa.CheckConstraint("size_bytes > 0", name="ck_attachments_size_positive"),
        _fk("attachments", "draft_id", "form_drafts", "RESTRICT"),
        _fk("attachments", "request_id", "service_requests", "RESTRICT"),
        _fk("attachments", "owner_user_id", "users", "RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_attachments"),
        sa.UniqueConstraint("storage_key", name="uq_attachments_storage_key"),
        sa.UniqueConstraint("draft_id", "telegram_file_unique_id", name="uq_attachments_draft_id"),
        sa.UniqueConstraint(
            "request_id", "telegram_file_unique_id", name="uq_attachments_request_id"
        ),
    )
    op.create_index("ix_attachments_draft_id", "attachments", ["draft_id"])
    op.create_index("ix_attachments_request_id", "attachments", ["request_id"])
    op.create_index("ix_attachments_owner_user_id", "attachments", ["owner_user_id"])
    op.create_table(
        "consent_records",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("consent_type", sa.String(32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        _fk("consent_records", "user_id", "users", "CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_consent_records"),
        sa.UniqueConstraint(
            "user_id", "consent_type", "version", name="uq_consent_records_user_id"
        ),
    )


def downgrade() -> None:
    op.drop_table("consent_records")
    op.drop_table("attachments")
    op.drop_table("request_status_events")
    op.drop_table("service_requests")
    op.drop_table("form_drafts")
    op.drop_table("services")
    op.drop_table("provider_licences")
    op.drop_table("providers")
