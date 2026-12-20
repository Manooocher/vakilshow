"""The legal service catalogue (data, not code) and the rule for accepting requests."""

import logging
from datetime import date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.logging import log_event
from app.models import LegalService, Provider, ProviderLicence
from app.persian import tehran_today
from app.repositories import legal_services as repo
from app.texts import fa

logger = logging.getLogger(__name__)

SAMPLE_SERVICE_CODE = "sample-contract-review"


async def current(session: AsyncSession) -> LegalService | None:
    """The service the menu button opens: the first active one by sort order."""
    return await repo.first_active(session)


async def lawyer_qualified(session: AsyncSession, provider_id: int | None, now: datetime) -> bool:
    """The licence gate (AC-26), as the database trigger services_activation_gate applies it:
    the lawyer is an active ADMIN with a licence an OWNER verified, valid today in Tehran."""
    if provider_id is None:
        return False
    return await repo.linked_to_active_admin(session, provider_id) and await repo.has_valid_licence(
        session, provider_id, tehran_today(now)
    )


async def is_open(session: AsyncSession, service: LegalService, now: datetime) -> bool:
    """A service accepts requests only while it is active and its lawyer passes the licence
    gate today. The trigger checks at activation; this also catches a licence that expired
    since, or a lawyer whose access was removed."""
    return service.is_active and await lawyer_qualified(session, service.provider_id, now)


async def seed_sample(session: AsyncSession, today: date) -> bool:
    """Add a sample lawyer, licence and service for development. Returns False if present.

    All three are marked as samples: production refuses to start while one is active. The
    licence waits for an OWNER to verify it and the service starts inactive: activating it
    goes through the licence gate in the staff panel, like a real one.
    """
    if await repo.get_by_code(session, SAMPLE_SERVICE_CODE) is not None:
        return False
    provider = Provider(display_name=fa.SAMPLE_PROVIDER_NAME, is_sample=True)
    session.add(provider)
    await session.flush()
    session.add(
        ProviderLicence(
            provider_id=provider.id,
            licence_number="SAMPLE-0000",
            issuing_body="SAMPLE",
            valid_until=today + timedelta(days=365),
            status="pending",
        )
    )
    session.add(
        LegalService(
            code=SAMPLE_SERVICE_CODE,
            title=fa.SAMPLE_SERVICE_TITLE,
            description=fa.SAMPLE_SERVICE_DESCRIPTION,
            out_of_scope=fa.SAMPLE_SERVICE_OUT_OF_SCOPE,
            required_documents=fa.SAMPLE_SERVICE_DOCUMENTS,
            provider_id=provider.id,
            is_active=False,
            is_sample=True,
        )
    )
    await session.commit()
    log_event(logger, "service.sample_added", provider_id=provider.id)
    return True
