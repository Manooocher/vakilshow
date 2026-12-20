from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LegalService, Provider, ProviderLicence, StaffMember


async def first_active(session: AsyncSession) -> LegalService | None:
    stmt = (
        select(LegalService)
        .where(LegalService.is_active.is_(True))
        .order_by(LegalService.sort_order, LegalService.id)
        .limit(1)
    )
    return (await session.scalars(stmt)).first()


async def get(session: AsyncSession, service_id: int) -> LegalService | None:
    return await session.get(LegalService, service_id)


async def get_by_code(session: AsyncSession, code: str) -> LegalService | None:
    return (await session.scalars(select(LegalService).where(LegalService.code == code))).first()


async def has_valid_licence(session: AsyncSession, provider_id: int, today: date) -> bool:
    """A licence an OWNER verified, still valid on `today` (Tehran)."""
    stmt = select(ProviderLicence.id).where(
        ProviderLicence.provider_id == provider_id,
        ProviderLicence.status == "verified",
        ProviderLicence.verified_by.is_not(None),
        ProviderLicence.valid_until >= today,
    )
    return (await session.scalars(stmt.limit(1))).first() is not None


async def linked_to_active_admin(session: AsyncSession, provider_id: int) -> bool:
    stmt = (
        select(Provider.id)
        .join(StaffMember, StaffMember.id == Provider.staff_member_id)
        .where(
            Provider.id == provider_id,
            StaffMember.is_active.is_(True),
            StaffMember.role == "ADMIN",
        )
    )
    return (await session.scalars(stmt)).first() is not None


async def count_active_samples(session: AsyncSession) -> int:
    services = select(func.count()).where(
        LegalService.is_active.is_(True), LegalService.is_sample.is_(True)
    )
    return int((await session.scalar(services)) or 0)


async def sample_providers_in_use(session: AsyncSession) -> int:
    stmt = (
        select(func.count(func.distinct(Provider.id)))
        .join(LegalService, LegalService.provider_id == Provider.id)
        .where(Provider.is_sample.is_(True), LegalService.is_active.is_(True))
    )
    return int((await session.scalar(stmt)) or 0)


async def active_texts(session: AsyncSession) -> list[tuple[str, str, str, str]]:
    stmt = select(
        LegalService.title,
        LegalService.description,
        LegalService.out_of_scope,
        LegalService.required_documents,
    ).where(LegalService.is_active.is_(True))
    return [(a, b, c, d) for a, b, c, d in (await session.execute(stmt)).all()]
