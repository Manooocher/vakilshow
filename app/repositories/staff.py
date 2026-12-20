"""Staff members, invites, lawyers' licences and the audit log."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AuditLog,
    LegalService,
    Provider,
    ProviderLicence,
    StaffInvite,
    StaffMember,
    User,
)


async def active_for_user(session: AsyncSession, user_id: int) -> StaffMember | None:
    stmt = select(StaffMember).where(
        StaffMember.user_id == user_id, StaffMember.is_active.is_(True)
    )
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def for_user(session: AsyncSession, user_id: int) -> StaffMember | None:
    stmt = select(StaffMember).where(StaffMember.user_id == user_id)
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def get(session: AsyncSession, staff_id: int, *, lock: bool = False) -> StaffMember | None:
    stmt = select(StaffMember).where(StaffMember.id == staff_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def active_owner(session: AsyncSession) -> StaffMember | None:
    stmt = select(StaffMember).where(StaffMember.role == "OWNER", StaffMember.is_active.is_(True))
    return (await session.scalars(stmt)).first()


async def list_active(session: AsyncSession) -> Sequence[StaffMember]:
    stmt = select(StaffMember).where(StaffMember.is_active.is_(True)).order_by(StaffMember.id)
    return (await session.scalars(stmt)).all()


async def user_of(session: AsyncSession, staff: StaffMember) -> User:
    user = await session.get(User, staff.user_id)
    if user is None:  # impossible: foreign key
        raise LookupError("staff user")
    return user


async def add_invite(session: AsyncSession, invite: StaffInvite) -> StaffInvite:
    session.add(invite)
    await session.flush()
    return invite


async def invite_by_hash(session: AsyncSession, token_sha256: str) -> StaffInvite | None:
    stmt = select(StaffInvite).where(StaffInvite.token_sha256 == token_sha256).with_for_update()
    return (await session.scalars(stmt)).first()


async def provider_of_staff(session: AsyncSession, staff_id: int) -> Provider | None:
    stmt = select(Provider).where(Provider.staff_member_id == staff_id)
    return (await session.scalars(stmt)).first()


async def providers(session: AsyncSession) -> Sequence[Provider]:
    return (await session.scalars(select(Provider).order_by(Provider.id))).all()


async def provider(
    session: AsyncSession, provider_id: int, *, lock: bool = False
) -> Provider | None:
    stmt = select(Provider).where(Provider.id == provider_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def latest_licence(session: AsyncSession, provider_id: int) -> ProviderLicence | None:
    stmt = (
        select(ProviderLicence)
        .where(ProviderLicence.provider_id == provider_id)
        .order_by(ProviderLicence.id.desc())
        .limit(1)
    )
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def licence(
    session: AsyncSession, licence_id: int, *, lock: bool = True
) -> ProviderLicence | None:
    stmt = select(ProviderLicence).where(ProviderLicence.id == licence_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def services(session: AsyncSession) -> Sequence[LegalService]:
    stmt = select(LegalService).order_by(LegalService.sort_order, LegalService.id)
    return (await session.scalars(stmt.execution_options(populate_existing=True))).all()


async def service(
    session: AsyncSession, service_id: int, *, lock: bool = False
) -> LegalService | None:
    stmt = select(LegalService).where(LegalService.id == service_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await session.scalars(stmt.execution_options(populate_existing=True))).first()


async def services_of_provider(session: AsyncSession, provider_id: int) -> list[int]:
    stmt = select(LegalService.id).where(LegalService.provider_id == provider_id)
    return list((await session.scalars(stmt)).all())


async def deactivate_services_of_provider(session: AsyncSession, provider_id: int) -> list[int]:
    stmt = (
        update(LegalService)
        .where(LegalService.provider_id == provider_id, LegalService.is_active.is_(True))
        .values(is_active=False)
        .returning(LegalService.id)
    )
    return list((await session.scalars(stmt)).all())


async def audit(
    session: AsyncSession,
    action: str,
    target_type: str,
    target_id: int | None,
    *,
    actor_staff_id: int | None = None,
    details: dict[str, int | str] | None = None,
) -> None:
    await session.execute(
        insert(AuditLog).values(
            actor_type="system" if actor_staff_id is None else "staff",
            actor_staff_id=actor_staff_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details or {},
        )
    )


async def mark_invite_used(
    session: AsyncSession, invite_id: int, user_id: int, now: datetime
) -> None:
    await session.execute(
        update(StaffInvite)
        .where(StaffInvite.id == invite_id)
        .values(used_at=now, used_by_user_id=user_id)
    )
