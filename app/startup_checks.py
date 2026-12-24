"""Checks that stop a production start while owner content or test data remain."""

import hashlib

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import DEV_DB_PASSWORD, CoreSettings, StorageSettings
from app.crypto import decode_key
from app.repositories import catalog, legal_services
from app.texts import fa

MARKER = "TODO_OWNER"

# SHA-256 of the test encryption key that compose.yaml publishes for the test container.
PUBLISHED_TEST_KEYS = {"fc7d639387c495d2f00f1a3e7e282ba53106b482f91517a6cf2f5d1531a8e0df"}


def texts_with_marker() -> list[str]:
    return sorted(
        name
        for name, value in vars(fa).items()
        if not name.startswith("_") and isinstance(value, str) and MARKER in value
    )


def text_hash(name: str) -> str:
    text = getattr(fa, name)
    if not isinstance(text, str):
        raise TypeError(f"fa.LEGAL_REVIEW names {name}, which is not a text")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def texts_awaiting_legal_review() -> list[str]:
    """Texts whose current wording the owner has not approved (fa.LEGAL_REVIEW)."""
    return sorted(
        name for name, approved in fa.LEGAL_REVIEW.items() if approved != text_hash(name)
    )


async def production_problems(settings: CoreSettings, session: AsyncSession) -> list[str]:
    problems = [f"text {name} still contains {MARKER}" for name in texts_with_marker()]
    problems += [
        f"text {name} awaits the owner's legal review (fa.LEGAL_REVIEW; sha256 {text_hash(name)})"
        for name in texts_awaiting_legal_review()
    ]
    for title, description in await catalog.active_texts(session):
        if MARKER in title or MARKER in description:
            problems.append(f"an active free file still contains {MARKER}")
            break
    samples = await catalog.count_active_samples(session)
    if samples:
        problems.append(f"{samples} sample file(s) are active")
    for texts in await legal_services.active_texts(session):
        if any(MARKER in text for text in texts):
            problems.append(f"an active legal service still contains {MARKER}")
            break
    services = await legal_services.count_active_samples(session)
    if services:
        problems.append(f"{services} sample legal service(s) are active")
    providers = await legal_services.sample_providers_in_use(session)
    if providers:
        problems.append(f"{providers} sample lawyer(s) provide an active service")
    if settings.postgres_password.get_secret_value() == DEV_DB_PASSWORD:
        problems.append("the development database password is in use")
    problems += [f"{name} is not set (OD_D13)" for name in settings.retention_unset()]
    if settings.offline_copy_password is None:
        problems.append("OFFLINE_COPY_PASSWORD is not set (offline copy of open cases)")
    if settings.backup_public_key is None:
        problems.append("BACKUP_PUBLIC_KEY is not set (no backup can be made)")
    if settings.backup_retention_days is None:
        problems.append("BACKUP_RETENTION_DAYS is not set (OD_D13)")
    if isinstance(settings, StorageSettings):
        key = decode_key(settings.data_encryption_key.get_secret_value())
        if hashlib.sha256(key).hexdigest() in PUBLISHED_TEST_KEYS:
            problems.append("the published test encryption key is in use")
    return problems
