"""Tables of slices 1-3. The full release 1 model is in docs/decisions.md (ERD).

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
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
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
    # NULL once the person deleted their data (status 'deleted'); a later visit makes a new
    # row.
    telegram_user_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="active")
    first_source_code: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = _now()
    last_seen_at: Mapped[datetime] = _now()
    erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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


STAFF_ROLES = ("OWNER", "ADMIN", "OPERATOR", "CONTENT_EDITOR")
INVITABLE_ROLES = ("ADMIN", "OPERATOR", "CONTENT_EDITOR")


class StaffMember(Base):
    """A member of the office in the staff panel. The OWNER comes from OWNER_TELEGRAM_ID;
    everyone else joins through a one-time invite link."""

    __tablename__ = "staff_members"
    __table_args__ = (
        CheckConstraint("role IN ('OWNER', 'ADMIN', 'OPERATOR', 'CONTENT_EDITOR')", name="role"),
        # At most one active OWNER.
        Index(
            "uq_staff_members_active_owner",
            "role",
            unique=True,
            postgresql_where=text("role = 'OWNER' AND is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = _now()
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Provider(Base):
    """A lawyer who provides a service: an ADMIN staff member once linked."""

    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    staff_member_id: Mapped[int | None] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT"), unique=True
    )
    is_sample: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = _now()


LICENCE_STATUSES = ("pending", "verified", "revoked")


class ProviderLicence(Base):
    """A provider's licence. Only an active OWNER marks it verified (service layer and the
    trigger provider_licences_verifier in migration 0003)."""

    __tablename__ = "provider_licences"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'verified', 'revoked')", name="status"),
        CheckConstraint(
            "status <> 'verified' OR (verified_by IS NOT NULL AND verified_at IS NOT NULL)",
            name="verified_has_verifier",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("providers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    licence_number: Mapped[str] = mapped_column(String(64), nullable=False)
    issuing_body: Mapped[str] = mapped_column(String(128), nullable=False)
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    verified_by: Mapped[int | None] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT")
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now()


# AC-26: a fixed «petition drafting» service is not offered in release 1.
FORBIDDEN_SERVICE_PHRASE = "تنظیم دادخواست"
# The ban compares a folded form, so ZWNJ, Arabic letters or odd spaces do not slip past it:
# Arabic yeh, kaf and alef maksura become Persian; spaces, ZWNJ/ZWJ, NBSP, direction marks
# and tatweel are removed. Mirrored in the CHECK (migration 0004) through translate().
PHRASE_FOLD_FROM = "يكى"
PHRASE_FOLD_TO = "یکی"
PHRASE_STRIP = " \t\n\r\u00a0\u200b\u200c\u200d\u200e\u200f\u2009\u202f\ufeff\u0640"
FOLDED_FORBIDDEN_PHRASE = "تنظیمدادخواست"


def fold_phrase(text: str) -> str:
    return text.translate(str.maketrans(PHRASE_FOLD_FROM, PHRASE_FOLD_TO, PHRASE_STRIP))


def _no_petition_sql(column: str) -> str:
    return (
        f"position('{FOLDED_FORBIDDEN_PHRASE}' in "
        f"translate({column}, '{PHRASE_FOLD_FROM}{PHRASE_STRIP}', '{PHRASE_FOLD_TO}')) = 0"
    )


class LegalService(Base):
    """A legal service in the catalogue. Accepts requests only while open (see
    app.services.legal_services.is_open). Activation needs a lawyer with a verified licence:
    the trigger services_activation_gate (migration 0003) refuses it otherwise (AC-26)."""

    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("NOT is_active OR provider_id IS NOT NULL", name="active_has_provider"),
        CheckConstraint(
            f"{_no_petition_sql('title')} AND {_no_petition_sql('description')}",
            name="no_petition_drafting",
        ),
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
    # NULL once the content was erased (retention or the person's deletion; erased_at).
    answers_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    deadline_declared: Mapped[bool] = mapped_column(Boolean, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    submitted_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()
    erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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
    actor_staff_id: Mapped[int | None] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT")
    )
    reason_code: Mapped[str | None] = mapped_column(String(32))
    reason_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = _now()


ATTACHMENT_MIME_TYPES = ("application/pdf", "image/jpeg", "image/png")


class Attachment(Base):
    """An uploaded document. The file on disk and its original name are encrypted.

    It belongs to a draft until submission and to the request afterwards, or to a support
    ticket: exactly one of draft_id, request_id and ticket_id is set. Files sent in answer to
    an office question also carry information_request_id; result files carry delivery_id;
    ticket files carry support_message_id once their message is sent.

    status 'pending' is a file not yet sent (an answer, a result or a ticket message still
    being written): staff and customers see only 'accepted' files.
    """

    __tablename__ = "attachments"
    __table_args__ = (
        UniqueConstraint("draft_id", "telegram_file_unique_id"),
        UniqueConstraint("request_id", "telegram_file_unique_id"),
        UniqueConstraint("ticket_id", "telegram_file_unique_id"),
        CheckConstraint("num_nonnulls(draft_id, request_id, ticket_id) = 1", name="one_parent"),
        CheckConstraint("delivery_id IS NULL OR request_id IS NOT NULL", name="delivery_parent"),
        CheckConstraint(
            "support_message_id IS NULL OR ticket_id IS NOT NULL", name="message_parent"
        ),
        CheckConstraint("uploaded_by IN ('customer', 'staff')", name="uploaded_by"),
        CheckConstraint(
            "status IN ('quarantine', 'pending', 'accepted', 'rejected', 'deleted')", name="status"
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
    information_request_id: Mapped[int | None] = mapped_column(
        ForeignKey("information_requests.id", ondelete="RESTRICT"), index=True
    )
    delivery_id: Mapped[int | None] = mapped_column(
        ForeignKey("deliveries.id", ondelete="RESTRICT"), index=True
    )
    ticket_id: Mapped[int | None] = mapped_column(
        ForeignKey("support_tickets.id", ondelete="RESTRICT"), index=True
    )
    support_message_id: Mapped[int | None] = mapped_column(
        ForeignKey("support_messages.id", ondelete="RESTRICT"), index=True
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


class StaffInvite(Base):
    """A one-time invite link. Only the SHA-256 of the token is stored."""

    __tablename__ = "staff_invites"
    __table_args__ = (
        CheckConstraint("role IN ('ADMIN', 'OPERATOR', 'CONTENT_EDITOR')", name="role"),
        CheckConstraint("provider_id IS NULL OR role = 'ADMIN'", name="lawyer_is_admin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("providers.id", ondelete="RESTRICT"))
    created_by: Mapped[int] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))


INPUT_KINDS = (
    "question",
    "quote",
    "search",
    "answer",
    "phone",
    "agreement",
    "payment",
    "delivery",
    "ticket",
    "ticket_reply",
    "ticket_answer",
)


class PendingInput(Base):
    """What the next typed text (or contact) of a person is for, outside the request form.

    One per user. Like form drafts, it takes input only while is_focused; any other button or
    command clears the flag. data_enc holds what was typed so far.
    """

    __tablename__ = "pending_inputs"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('question', 'quote', 'search', 'answer', 'phone', 'agreement', 'payment',"
            " 'delivery', 'ticket', 'ticket_reply', 'ticket_answer')",
            name="kind",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[int | None] = mapped_column(BigInteger)
    step: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    data_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    is_focused: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    updated_at: Mapped[datetime] = _now()


class InformationRequest(Base):
    """A question from the office and the customer's answer. One open question per request."""

    __tablename__ = "information_requests"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'answered', 'cancelled')", name="status"),
        Index(
            "uq_information_requests_open",
            "request_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    asked_by: Mapped[int] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT"), nullable=False
    )
    question_enc: Mapped[bytes | None] = mapped_column(LargeBinary)  # NULL: erased
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="open")
    answer_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    asked_at: Mapped[datetime] = _now()
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


QUOTE_STATUSES = ("sent", "accepted", "rejected", "expired", "withdrawn")


class Quote(Base):
    """A fee offer from the service's lawyer. Amount in toman. One open offer per request."""

    __tablename__ = "quotes"
    __table_args__ = (
        CheckConstraint(
            "status IN ('sent', 'accepted', 'rejected', 'expired', 'withdrawn')", name="status"
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
        Index(
            "uq_quotes_open",
            "request_id",
            unique=True,
            postgresql_where=text("status = 'sent'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="IRT")
    scope_enc: Mapped[bytes | None] = mapped_column(LargeBinary)  # NULL: erased
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="sent")
    created_by: Mapped[int] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = _now()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContactDetail(Base):
    """A phone number the customer chose to share after accepting a quote, with consent."""

    __tablename__ = "contact_details"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    request_id: Mapped[int] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    consent_record_id: Mapped[int] = mapped_column(
        ForeignKey("consent_records.id", ondelete="RESTRICT"), nullable=False
    )
    phone_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = _now()


class Agreement(Base):
    """The contract with the lawyer was signed outside the bot (ERD: agreements). One per
    request. payment_first decides the next state: awaiting_payment or in_progress."""

    __tablename__ = "agreements"
    __table_args__ = (CheckConstraint("status IN ('signed', 'cancelled')", name="status"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    quote_id: Mapped[int] = mapped_column(
        ForeignKey("quotes.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="signed")
    signed_on: Mapped[date] = mapped_column(Date, nullable=False)
    payment_first: Mapped[bool] = mapped_column(Boolean, nullable=False)
    recorded_by: Mapped[int] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT"), nullable=False
    )
    recorded_at: Mapped[datetime] = _now()


class Payment(Base):
    """Staff saw the fee arrive outside the bot (ERD: payments). The reference (a bank
    tracking number or ledger entry) is encrypted. One verified payment per request."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("status IN ('verified', 'cancelled')", name="status"),
        Index(
            "uq_payments_verified",
            "request_id",
            unique=True,
            postgresql_where=text("status = 'verified'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="verified")
    reference_enc: Mapped[bytes | None] = mapped_column(LargeBinary)  # NULL: erased
    verified_by: Mapped[int] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT"), nullable=False
    )
    verified_at: Mapped[datetime] = _now()


class Delivery(Base):
    """The lawyer's result: a note and files. A draft (delivered_at NULL) while the lawyer
    writes it; files attach to the draft as 'pending'. One per request."""

    __tablename__ = "deliveries"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    note_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_by: Mapped[int] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = _now()
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


TICKET_STATUSES = ("draft", "open", "answered", "closed")
TICKET_CATEGORIES = ("request", "bot", "privacy", "other")


class SupportTicket(Base):
    """A support conversation (BRIEF §17): code, category, status and who handles it.

    'draft' while the person writes the first message (one per person, seen by nobody);
    'open' waits for staff, 'answered' waits for the person, 'closed' takes no messages.
    """

    __tablename__ = "support_tickets"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'open', 'answered', 'closed')", name="status"),
        CheckConstraint("category IN ('request', 'bot', 'privacy', 'other')", name="category"),
        CheckConstraint("request_id IS NULL OR category = 'request'", name="request_category"),
        Index(
            "uq_support_tickets_draft",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'draft'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ticket_code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    request_id: Mapped[int | None] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="draft")
    assigned_staff_id: Mapped[int | None] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SupportMessage(Base):
    """One message in a ticket. The text is encrypted; files are attachments with
    support_message_id."""

    __tablename__ = "support_messages"
    __table_args__ = (
        CheckConstraint("sender_type IN ('customer', 'staff')", name="sender_type"),
        CheckConstraint(
            "(sender_type = 'staff') = (sender_staff_id IS NOT NULL)", name="staff_sender"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("support_tickets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sender_type: Mapped[str] = mapped_column(String(16), nullable=False)
    sender_staff_id: Mapped[int | None] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT")
    )
    body_enc: Mapped[bytes | None] = mapped_column(LargeBinary)  # NULL: erased
    # input:{pending_input_id}: the draft a message was sent from. A second send of the same
    # draft (a double tap, a redelivered update) is refused here (verifier slice 4, F-1).
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = _now()


NOTIFICATION_STATUSES = ("pending", "sent", "failed", "undeliverable")


class Notification(Base):
    """Outbox. Written in the transaction of the change it announces; a worker sends it.

    No free text: the template renders from the ids in params at send time.
    """

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'sent', 'failed', 'undeliverable')", name="status"),
        Index(
            "ix_notifications_due",
            "next_attempt_at",
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    recipient_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    request_id: Mapped[int | None] = mapped_column(
        ForeignKey("service_requests.id", ondelete="RESTRICT"), index=True
    )
    template_key: Mapped[str] = mapped_column(String(32), nullable=False)
    params: Mapped[dict[str, int]] = mapped_column(JSONB, nullable=False, server_default="{}")
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    next_attempt_at: Mapped[datetime] = _now()
    last_error: Mapped[str | None] = mapped_column(String(64))
    idempotency_key: Mapped[str] = mapped_column(String(96), unique=True, nullable=False)
    created_at: Mapped[datetime] = _now()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DocumentAccessLog(Base):
    """Append-only: every time a staff member asks to see a document, and the result."""

    __tablename__ = "document_access_logs"
    __table_args__ = (CheckConstraint("result IN ('sent', 'denied', 'failed')", name="result"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    attachment_id: Mapped[int] = mapped_column(
        ForeignKey("attachments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[int] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(16), nullable=False, server_default="view")
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    occurred_at: Mapped[datetime] = _now()


class PendingMessageDeletion(Base):
    """A protected message with case data, to be deleted 24 hours after it was sent."""

    __tablename__ = "pending_message_deletions"
    __table_args__ = (
        UniqueConstraint("chat_id", "message_id"),
        Index(
            "ix_pending_message_deletions_due",
            "delete_due_at",
            postgresql_where=text("done_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    message_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # When Telegram took the message: the 48-hour limit on deleting counts from here (F13).
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    delete_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[str | None] = mapped_column(String(16))


class AuditLog(Base):
    """Append-only record of OWNER actions and staff changes. Ids only, no content."""

    __tablename__ = "audit_logs"
    __table_args__ = (CheckConstraint("actor_type IN ('staff', 'system')", name="actor_type"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_staff_id: Mapped[int | None] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT")
    )
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[int | None] = mapped_column(BigInteger)
    details: Mapped[dict[str, int | str]] = mapped_column(
        JSONB, nullable=False, server_default="{}"
    )
    created_at: Mapped[datetime] = _now()


class AccessLog(Base):
    """Append-only: a staff member saw a case or a ticket, or an offline copy was made
    (verifier F11; AC-21). Document views stay in document_access_logs. Ids only."""

    __tablename__ = "access_logs"
    __table_args__ = (
        CheckConstraint("actor IN ('staff', 'bot', 'server')", name="actor"),
        CheckConstraint("(actor = 'staff') = (staff_id IS NOT NULL)", name="staff_actor"),
        CheckConstraint("target_type IN ('request', 'ticket', 'offline_copy')", name="target_type"),
        CheckConstraint("result IN ('shown', 'denied')", name="result"),
        Index("ix_access_logs_target", "target_type", "target_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    actor: Mapped[str] = mapped_column(String(16), nullable=False)
    staff_id: Mapped[int | None] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT"), index=True
    )
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[int | None] = mapped_column(BigInteger)
    result: Mapped[str] = mapped_column(String(16), nullable=False, server_default="shown")
    occurred_at: Mapped[datetime] = _now()


class ErasureRecord(Base):
    """What was erased, why and when: retention evidence. One row per thing erased, so
    erasing twice is refused by the database."""

    __tablename__ = "erasure_records"
    __table_args__ = (
        UniqueConstraint("kind", "target_id"),
        CheckConstraint("kind IN ('user', 'request', 'ticket', 'draft')", name="kind"),
        CheckConstraint("reason IN ('person', 'retention')", name="reason"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reason: Mapped[str] = mapped_column(String(16), nullable=False)
    erased_at: Mapped[datetime] = _now()


class RetentionRun(Base):
    """One run of the automatic clean-up and what it removed."""

    __tablename__ = "retention_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    drafts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    requests: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    tickets: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    inputs: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    files: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")


class OfflineCopy(Base):
    """An encrypted offline copy of the open cases sent to the OWNER (AC-28). The
    fingerprint of its content tells whether the list changed since."""

    __tablename__ = "offline_copies"
    __table_args__ = (
        CheckConstraint("trigger IN ('owner', 'daily', 'server')", name="trigger"),
        CheckConstraint("status IN ('sent', 'failed')", name="status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    trigger: Mapped[str] = mapped_column(String(16), nullable=False)
    staff_id: Mapped[int | None] = mapped_column(
        ForeignKey("staff_members.id", ondelete="RESTRICT")
    )
    open_count: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = _now()


BACKUP_REASONS = ("key", "dump", "files", "space", "other")


class BackupRun(Base):
    """One backup attempt (AC-20): its file, size and checksum, what it holds, and the
    result of the restore test run on it. At most one runs at a time."""

    __tablename__ = "backup_runs"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'ok', 'failed')", name="status"),
        CheckConstraint(
            "reason IS NULL OR reason IN ('key', 'dump', 'files', 'space', 'other')",
            name="reason",
        ),
        CheckConstraint("(status = 'failed') = (reason IS NOT NULL)", name="failed_reason"),
        CheckConstraint(
            "status <> 'ok' OR (file_name IS NOT NULL AND sha256 IS NOT NULL"
            " AND size_bytes IS NOT NULL AND finished_at IS NOT NULL)",
            name="ok_complete",
        ),
        Index(
            "uq_backup_runs_one_running",
            "status",
            unique=True,
            postgresql_where=text("status = 'running'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    started_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="running")
    reason: Mapped[str | None] = mapped_column(String(16))
    file_name: Mapped[str | None] = mapped_column(String(64), unique=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(String(64))
    records: Mapped[int | None] = mapped_column(BigInteger)
    files: Mapped[int | None] = mapped_column(Integer)
    # The file was removed from the server after BACKUP_RETENTION_DAYS.
    file_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    restore_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    restore_ok: Mapped[bool | None] = mapped_column(Boolean)
