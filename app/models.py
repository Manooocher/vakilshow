"""Tables of slices 1-2. The full release 1 model is in docs/decisions.md (ERD).

Columns ending in _enc hold AES-256-GCM blobs from app.crypto, never plain text.
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class User(Base):
    """A Telegram user. Stores no name, username or phone (data minimisation)."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'blocked_bot', 'deleted')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="active")
    first_source_code: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = _now()
    last_seen_at: Mapped[datetime] = _now()


class ReferralEvent(Base):
    """First entry of a user through a given deep-link source. One row per (user, source)."""

    __tablename__ = "referral_events"
    __table_args__ = (UniqueConstraint("user_id", "source_code"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_code: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = _now()


class FreeFile(Base):
    """A free file in the catalogue. No price columns: paid files are out of release 1."""

    __tablename__ = "free_files"
    __table_args__ = (CheckConstraint("size_bytes > 0", name="size_positive"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    display_filename: Mapped[str] = mapped_column(String(128), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    telegram_file_id: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    is_sample: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = _now()


class FileDelivery(Base):
    """Log of free file deliveries. The unique key makes a double tap send only once."""

    __tablename__ = "file_deliveries"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key"),
        CheckConstraint("status IN ('pending', 'sent', 'failed')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    free_file_id: Mapped[int] = mapped_column(
        ForeignKey("free_files.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False, server_default="pending")
    created_at: Mapped[datetime] = _now()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ServiceHeartbeat(Base):
    """Liveness of the bot process and of its connection to Telegram."""

    __tablename__ = "service_heartbeats"

    name: Mapped[str] = mapped_column(String(32), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_beat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_telegram_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Provider(Base):
    """A lawyer who provides a service. Linked to a staff member in slice 3."""

    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    is_sample: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = _now()


LICENCE_STATUSES = ("pending", "verified", "revoked")


class ProviderLicence(Base):
    """A provider's licence. Only an OWNER marks it verified (enforced from slice 3)."""

    __tablename__ = "provider_licences"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'verified', 'revoked')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("providers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    licence_number: Mapped[str] = mapped_column(String(64), nullable=False)
    issuing_body: Mapped[str] = mapped_column(String(128), nullable=False)
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    # Becomes a foreign key to staff_members in slice 3.
    verified_by: Mapped[int | None] = mapped_column(BigInteger)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now()


class LegalService(Base):
    """A legal service in the catalogue. Accepts requests only while open (see
    app.services.legal_services.is_open)."""

    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("NOT is_active OR provider_id IS NOT NULL", name="active_has_provider"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    out_of_scope: Mapped[str] = mapped_column(Text, nullable=False)
    required_documents: Mapped[str] = mapped_column(Text, nullable=False)
    provider_id: Mapped[int | None] = mapped_column(
        ForeignKey("providers.id", ondelete="RESTRICT"), index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    is_sample: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    form_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = _now()


class FormDraft(Base):
    """Form progress, kept in PostgreSQL so it survives a restart. One per (user, service).

    is_focused: the form screen is the one the person is looking at, so text or files they
    send are answers. Any other button or command clears it.
    """

    __tablename__ = "form_drafts"
    __table_args__ = (
        UniqueConstraint("user_id", "service_id"),
        CheckConstraint("step BETWEEN 1 AND 6", name="step"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    step: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    answers_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    is_focused: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()


# The designed state machine (docs/ux/flows.md). Slice 2 reaches pending_review only.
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
_STATUS_LIST = ", ".join(f"'{s}'" for s in REQUEST_STATUSES)


class ServiceRequest(Base):
    __tablename__ = "service_requests"
    __table_args__ = (CheckConstraint(f"status IN ({_STATUS_LIST})", name="status"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tracking_code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    form_version: Mapped[int] = mapped_column(Integer, nullable=False)
    answers_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    deadline_declared: Mapped[bool] = mapped_column(Boolean, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    submitted_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()


class RequestStatusEvent(Base):
    """History of a request. idempotency_key makes a repeated update or tap a no-op."""

    __tablename__ = "request_status_events"
    __table_args__ = (
        CheckConstraint("actor_type IN ('customer', 'staff', 'system')", name="actor_type"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    reason_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = _now()


ATTACHMENT_MIME_TYPES = ("application/pdf", "image/jpeg", "image/png")


class Attachment(Base):
    """An uploaded document. The file on disk and its original name are encrypted.

    It belongs to a draft until submission and to the request afterwards: exactly one of
    draft_id and request_id is set.
    """

    __tablename__ = "attachments"
    __table_args__ = (
        UniqueConstraint("draft_id", "telegram_file_unique_id"),
        UniqueConstraint("request_id", "telegram_file_unique_id"),
        CheckConstraint("(draft_id IS NULL) <> (request_id IS NULL)", name="one_parent"),
        CheckConstraint("uploaded_by IN ('customer', 'staff')", name="uploaded_by"),
        CheckConstraint(
            "status IN ('quarantine', 'accepted', 'rejected', 'deleted')", name="status"
        ),
        CheckConstraint(
            "mime_type IN ('application/pdf', 'image/jpeg', 'image/png')", name="mime_type"
        ),
        CheckConstraint("size_bytes > 0", name="size_positive"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    draft_id: Mapped[int | None] = mapped_column(
        ForeignKey("form_drafts.id", ondelete="RESTRICT"), index=True
    )
    request_id: Mapped[int | None] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), index=True
    )
    owner_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    uploaded_by: Mapped[str] = mapped_column(String(16), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    original_name_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    mime_type: Mapped[str] = mapped_column(String(32), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_ciphertext: Mapped[str] = mapped_column(String(64), nullable=False)
    telegram_file_unique_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="accepted")
    created_at: Mapped[datetime] = _now()


class ConsentRecord(Base):
    """A versioned consent. Accepting the same version twice keeps the first record."""

    __tablename__ = "consent_records"
    __table_args__ = (UniqueConstraint("user_id", "consent_type", "version"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    consent_type: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    accepted_at: Mapped[datetime] = _now()
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
