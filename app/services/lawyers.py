"""Lawyers, their licences and the services they provide: the licence gate (AC-26).

Details are entered from the command line (add-lawyer, set-service). Only an active OWNER
verifies a licence and switches a service on, in the staff panel. The database enforces the
same rules with triggers (migration 0003), so a direct write cannot skip them.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.logging import log_event
from app.models import (
    FOLDED_FORBIDDEN_PHRASE,
    FORBIDDEN_SERVICE_PHRASE,
    LegalService,
    Provider,
    ProviderLicence,
    StaffMember,
    fold_phrase,
)
from app.persian import tehran_today
from app.repositories import legal_services as services_repo
from app.repositories import staff as repo
from app.services import staff as staff_service

logger = logging.getLogger(__name__)

# Why a service cannot be switched on; the panel maps each to a text.
NO_PROVIDER = "no_provider"
LICENCE = "licence"
NOT_LINKED = "not_linked"
FORBIDDEN_TITLE = "forbidden_title"


def has_forbidden_phrase(*texts: str) -> bool:
    return any(FOLDED_FORBIDDEN_PHRASE in fold_phrase(text) for text in texts)


def licence_state(licence: ProviderLicence | None, today: date) -> str:
    """none, pending, revoked, expired or verified."""
    if licence is None:
        return "none"
    if licence.status == "verified" and licence.valid_until < today:
        return "expired"
    return licence.status


@dataclass(frozen=True)
class ProviderView:
    provider: Provider
    licence: ProviderLicence | None
    licence_state: str
    linked: StaffMember | None


@dataclass(frozen=True)
class ServiceView:
    service: LegalService
    provider: ProviderView | None
    problems: list[str]


def _owner(member: StaffMember) -> bool:
    return member.role == "OWNER" and member.is_active


async def provider_view(session: AsyncSession, provider: Provider, now: datetime) -> ProviderView:
    licence = await repo.latest_licence(session, provider.id)
    return ProviderView(
        provider=provider,
        licence=licence,
        licence_state=licence_state(licence, tehran_today(now)),
        linked=await staff_service.linked_member(session, provider),
    )


async def gate_problems(session: AsyncSession, service: LegalService, now: datetime) -> list[str]:
    problems: list[str] = []
    if has_forbidden_phrase(service.title, service.description):
        problems.append(FORBIDDEN_TITLE)
    if service.provider_id is None:
        return [*problems, NO_PROVIDER]
    if not await services_repo.linked_to_active_admin(session, service.provider_id):
        problems.append(NOT_LINKED)
    if not await services_repo.has_valid_licence(session, service.provider_id, tehran_today(now)):
        problems.append(LICENCE)
    return problems


def _owner_read(viewer: StaffMember, what: str) -> bool:
    """Lawyers, licences and services are the OWNER's to see; checked here as well as in the
    handler (verifier F8)."""
    if _owner(viewer):
        return True
    log_event(logger, "staff.role_denied", staff_id=viewer.id, read=what)
    return False


async def overview(
    session: AsyncSession, viewer: StaffMember, now: datetime
) -> tuple[Sequence[LegalService], list[ProviderView]]:
    if not _owner_read(viewer, "lawyers"):
        await session.commit()
        return [], []
    services = await repo.services(session)
    providers = [await provider_view(session, p, now) for p in await repo.providers(session)]
    await session.commit()
    return services, providers


async def provider_detail(
    session: AsyncSession, viewer: StaffMember, provider_id: int, now: datetime
) -> ProviderView | None:
    if not _owner_read(viewer, "provider"):
        await session.commit()
        return None
    provider = await repo.provider(session, provider_id)
    view = None if provider is None else await provider_view(session, provider, now)
    await session.commit()
    return view


async def service_detail(
    session: AsyncSession, viewer: StaffMember, service_id: int, now: datetime
) -> ServiceView | None:
    if not _owner_read(viewer, "service"):
        await session.commit()
        return None
    service = await repo.service(session, service_id)
    if service is None:
        await session.commit()
        return None
    provider = None
    if service.provider_id is not None:
        found = await repo.provider(session, service.provider_id)
        provider = None if found is None else await provider_view(session, found, now)
    problems = await gate_problems(session, service, now)
    await session.commit()
    return ServiceView(service, provider, problems)


async def provider_of_licence(
    session: AsyncSession, viewer: StaffMember, licence_id: int, now: datetime
) -> ProviderView | None:
    """The lawyer whose current licence this is; None for an older or unknown licence."""
    licence = await repo.licence(session, licence_id, lock=False)
    view = (
        None
        if licence is None
        else await provider_detail(session, viewer, licence.provider_id, now)
    )
    if view is None or view.licence is None or view.licence.id != licence_id:
        await session.commit()
        return None
    return view


# OWNER actions. Each returns "ok" or why not: denied, stale, expired, gate.
async def verify_licence(
    session: AsyncSession, owner: StaffMember, licence_id: int, now: datetime
) -> str:
    licence = await repo.licence(session, licence_id)
    if not _owner(owner):
        await session.commit()
        return "denied"
    if licence is None or licence.status != "pending":
        await session.commit()
        return "stale"
    if licence.valid_until < tehran_today(now):
        await session.commit()
        return "expired"
    latest = await repo.latest_licence(session, licence.provider_id)
    if latest is None or latest.id != licence.id:
        await session.commit()
        return "stale"
    licence.status = "verified"
    licence.verified_by = owner.id
    licence.verified_at = now
    await session.flush()
    await repo.audit(
        session, "licence.verified", "provider_licence", licence.id, actor_staff_id=owner.id
    )
    await session.commit()
    log_event(logger, "licence.verified", licence_id=licence.id, staff_id=owner.id)
    return "ok"


async def revoke_licence(
    session: AsyncSession, owner: StaffMember, licence_id: int, now: datetime
) -> str:
    """Withdraw a verification. The lawyer's services stop taking requests at once;
    requests already made stay where they are."""
    licence = await repo.licence(session, licence_id)
    if not _owner(owner):
        await session.commit()
        return "denied"
    if licence is None or licence.status != "verified":
        await session.commit()
        return "stale"
    licence.status = "revoked"
    stopped = await repo.deactivate_services_of_provider(session, licence.provider_id)
    await session.flush()
    await repo.audit(
        session,
        "licence.revoked",
        "provider_licence",
        licence.id,
        actor_staff_id=owner.id,
        details={"services_stopped": len(stopped)},
    )
    for service_id in stopped:
        await repo.audit(
            session, "service.deactivated", "service", service_id, actor_staff_id=owner.id
        )
    await session.commit()
    log_event(logger, "licence.revoked", licence_id=licence.id, services_stopped=len(stopped))
    return "ok"


async def activate_service(
    session: AsyncSession, owner: StaffMember, service_id: int, now: datetime
) -> str:
    service = await repo.service(session, service_id, lock=True)
    if not _owner(owner):
        await session.commit()
        return "denied"
    if service is None or service.is_active:
        await session.commit()
        return "stale"
    if await gate_problems(session, service, now):
        await session.commit()
        log_event(logger, "service.activation_blocked", service_id=service_id)
        return "gate"
    service.is_active = True
    try:
        await session.flush()  # the trigger runs here
    except IntegrityError:
        await session.rollback()
        log_event(logger, "service.activation_blocked", service_id=service_id, by="trigger")
        return "gate"
    await repo.audit(session, "service.activated", "service", service.id, actor_staff_id=owner.id)
    await session.commit()
    log_event(logger, "service.activated", service_id=service.id, staff_id=owner.id)
    return "ok"


async def deactivate_service(session: AsyncSession, owner: StaffMember, service_id: int) -> str:
    service = await repo.service(session, service_id, lock=True)
    if not _owner(owner):
        await session.commit()
        return "denied"
    if service is None or not service.is_active:
        await session.commit()
        return "stale"
    service.is_active = False
    await session.flush()
    await repo.audit(session, "service.deactivated", "service", service.id, actor_staff_id=owner.id)
    await session.commit()
    log_event(logger, "service.deactivated", service_id=service.id, staff_id=owner.id)
    return "ok"


# Command line (app.cli)
class InvalidInputError(ValueError):
    pass


async def add_lawyer(
    session: AsyncSession,
    *,
    name: str,
    licence_number: str,
    issuing_body: str,
    valid_until: date,
) -> Provider:
    """A lawyer and their licence, waiting for an OWNER to verify it in the panel."""
    if not name.strip() or not licence_number.strip() or not issuing_body.strip():
        raise InvalidInputError("name, licence number and issuing body are required")
    provider = Provider(display_name=name.strip())
    session.add(provider)
    await session.flush()
    session.add(
        ProviderLicence(
            provider_id=provider.id,
            licence_number=licence_number.strip(),
            issuing_body=issuing_body.strip(),
            valid_until=valid_until,
            status="pending",
        )
    )
    await session.flush()
    await repo.audit(session, "provider.added", "provider", provider.id)
    await session.commit()
    log_event(logger, "provider.added", provider_id=provider.id)
    return provider


async def add_licence(
    session: AsyncSession,
    *,
    provider_id: int,
    licence_number: str,
    issuing_body: str,
    valid_until: date,
) -> ProviderLicence:
    """A renewed (or corrected) licence for an existing lawyer, waiting for an OWNER to
    verify it. A verified licence never changes (migration 0005); a new one replaces it in
    the panel once verified (verifier F7)."""
    if not licence_number.strip() or not issuing_body.strip():
        raise InvalidInputError("licence number and issuing body are required")
    provider = await repo.provider(session, provider_id)
    if provider is None:
        raise InvalidInputError(f"no provider with id {provider_id}")
    licence = ProviderLicence(
        provider_id=provider.id,
        licence_number=licence_number.strip(),
        issuing_body=issuing_body.strip(),
        valid_until=valid_until,
        status="pending",
    )
    session.add(licence)
    await session.flush()
    await repo.audit(session, "licence.added", "provider", provider.id)
    await session.commit()
    log_event(logger, "licence.added", provider_id=provider.id, licence_id=licence.id)
    return licence


async def set_service(
    session: AsyncSession,
    *,
    code: str,
    title: str,
    description: str,
    out_of_scope: str,
    required_documents: str,
    provider_id: int,
    sort_order: int = 0,
) -> tuple[LegalService, bool]:
    """Create a service (inactive) or replace its texts and lawyer. (service, created)

    Changing the lawyer of an active service switches it off: the OWNER activates it
    again, through the gate.
    """
    texts = (title, description, out_of_scope, required_documents)
    if not all(t.strip() for t in texts) or not code.strip():
        raise InvalidInputError("code and all texts are required")
    if has_forbidden_phrase(title, description):
        raise InvalidInputError(f"a service offering «{FORBIDDEN_SERVICE_PHRASE}» is not allowed")
    if await repo.provider(session, provider_id) is None:
        raise InvalidInputError("no lawyer with this id")
    service = await services_repo.get_by_code(session, code.strip())
    created = service is None
    if service is None:
        service = LegalService(code=code.strip(), is_active=False)
        session.add(service)
    elif service.provider_id != provider_id:
        service.is_active = False
    service.title = title.strip()
    service.description = description.strip()
    service.out_of_scope = out_of_scope.strip()
    service.required_documents = required_documents.strip()
    service.provider_id = provider_id
    service.sort_order = sort_order
    await session.flush()
    await repo.audit(
        session, "service.created" if created else "service.updated", "service", service.id
    )
    await session.commit()
    log_event(logger, "service.saved", service_id=service.id, created=created)
    return service, created
