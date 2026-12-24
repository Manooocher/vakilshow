"""Staff members: who they are, what they may see, how they join and leave.

Every staff action starts with `active(...)`: a person who is not an active staff member gets
nothing, whatever button they send (AC-04). Hidden buttons are not a security control.
"""

import hashlib
import logging
import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.logging import log_event
from app.models import INVITABLE_ROLES, Provider, ServiceRequest, StaffInvite, StaffMember
from app.repositories import staff as repo
from app.repositories import support as support_repo
from app.repositories import users as users_repo
from app.services import notifications

logger = logging.getLogger(__name__)

INVITE_PREFIX = "inv_"
INVITE_LIFETIME = timedelta(hours=24)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii", "replace")).hexdigest()


async def active(session: AsyncSession, user_id: int) -> StaffMember | None:
    return await repo.active_for_user(session, user_id)


# What a role may do (docs/ux/flows.md, برش ۳, role table).
async def case_scope(session: AsyncSession, staff: StaffMember) -> set[int] | None:
    """Services whose cases this member sees: None for all (OWNER), else their own services
    as the lawyer. OPERATOR, CONTENT_EDITOR, an ADMIN who is no lawyer and anyone
    deactivated see none."""
    if not staff.is_active:
        return set()
    if staff.role == "OWNER":
        return None
    if staff.role != "ADMIN":
        return set()
    provider = await repo.provider_of_staff(session, staff.id)
    if provider is None:
        return set()
    return set(await repo.services_of_provider(session, provider.id))


async def can_see(session: AsyncSession, staff: StaffMember, request: ServiceRequest) -> bool:
    scope = await case_scope(session, staff)
    return scope is None or request.service_id in scope


async def is_lawyer_of(session: AsyncSession, staff: StaffMember, request: ServiceRequest) -> bool:
    """The lawyer of the request's service: the only one who quotes or rejects."""
    if staff.role != "ADMIN":
        return False
    scope = await case_scope(session, staff)
    return scope is not None and request.service_id in scope


def sees_cases(staff: StaffMember) -> bool:
    return staff.is_active and staff.role in ("OWNER", "ADMIN")


def is_owner(staff: StaffMember) -> bool:
    """The OWNER, still active: a deactivated OWNER keeps the role name but no rights."""
    return staff.role == "OWNER" and staff.is_active


async def linked_member(session: AsyncSession, provider: Provider) -> StaffMember | None:
    """The active staff member who is this lawyer, if any. A deactivated one does not
    count: the lawyer can then be invited again, on a new account."""
    if provider.staff_member_id is None:
        return None
    member = await repo.get(session, provider.staff_member_id)
    return member if member is not None and member.is_active else None


# OWNER from configuration
async def sync_owner(session: AsyncSession, owner_telegram_id: int) -> StaffMember:
    """Make the account in OWNER_TELEGRAM_ID the only active OWNER. Run at bot start.

    A changed OWNER_TELEGRAM_ID deactivates the previous OWNER (audited).
    """
    user = await users_repo.touch(session, owner_telegram_id)
    for other in await repo.list_active(session):
        if other.role == "OWNER" and other.user_id != user.id:
            other.is_active = False
            other.deactivated_at = user.last_seen_at
            await session.flush()
            await repo.audit(session, "staff.owner_replaced", "staff_member", other.id)
            log_event(logger, "staff.owner_replaced", staff_id=other.id)
    found = await repo.for_user(session, user.id)
    if found is None:
        member = StaffMember(user_id=user.id, role="OWNER")
        session.add(member)
        await session.flush()
        await repo.audit(session, "staff.owner_added", "staff_member", member.id)
        log_event(logger, "staff.owner_added", staff_id=member.id)
    else:
        member = found
    if member.role != "OWNER" or not member.is_active:
        member.role = "OWNER"
        member.is_active = True
        member.deactivated_at = None
        await session.flush()
        await repo.audit(session, "staff.owner_restored", "staff_member", member.id)
        log_event(logger, "staff.owner_restored", staff_id=member.id)
    await session.commit()
    return member


# Invites
@dataclass(frozen=True)
class Invite:
    token: str
    role: str
    expires_at: datetime


async def create_invite(
    session: AsyncSession,
    owner: StaffMember,
    role: str,
    now: datetime,
    provider_id: int | None = None,
) -> Invite | None:
    """A one-time link for one person. Only the hash of the token is stored. None if the
    caller is not the OWNER, the role cannot be invited, or the lawyer is already linked."""
    if not is_owner(owner) or role not in INVITABLE_ROLES:
        return None
    if provider_id is not None:
        provider = await repo.provider(session, provider_id)
        if role != "ADMIN" or provider is None or await linked_member(session, provider):
            await session.commit()
            return None
    token = secrets.token_urlsafe(24)
    invite = await repo.add_invite(
        session,
        StaffInvite(
            token_sha256=token_hash(token),
            role=role,
            provider_id=provider_id,
            created_by=owner.id,
            expires_at=now + INVITE_LIFETIME,
        ),
    )
    await repo.audit(
        session,
        "staff.invite_created",
        "staff_invite",
        invite.id,
        actor_staff_id=owner.id,
        details={"role": role, "provider_id": provider_id or 0},
    )
    await session.commit()
    log_event(logger, "staff.invite_created", invite_id=invite.id, role=role)
    return Invite(token, role, invite.expires_at)


@dataclass(frozen=True)
class Joined:
    member: StaffMember


@dataclass(frozen=True)
class InviteInvalid:
    pass


@dataclass(frozen=True)
class AlreadyStaff:
    pass


async def accept_invite(
    session: AsyncSession, user_id: int, token: str, now: datetime
) -> Joined | InviteInvalid | AlreadyStaff:
    """Use an invite link. The invite row lock makes a second use (or a double tap) fail."""
    invite = await repo.invite_by_hash(session, token_hash(token))
    if invite is None or invite.used_at is not None or invite.expires_at <= now:
        await session.commit()
        log_event(logger, "staff.invite_invalid", user_id=user_id)
        return InviteInvalid()
    existing = await repo.for_user(session, user_id)
    if existing is not None and existing.is_active:
        await session.commit()
        log_event(logger, "staff.invite_already_staff", user_id=user_id, invite_id=invite.id)
        return AlreadyStaff()
    provider = None
    if invite.provider_id is not None:
        provider = await repo.provider(session, invite.provider_id, lock=True)
        if provider is None or await linked_member(session, provider) is not None:
            await session.commit()
            log_event(logger, "staff.invite_invalid", user_id=user_id, invite_id=invite.id)
            return InviteInvalid()
    if existing is None:
        member = StaffMember(user_id=user_id, role=invite.role, created_by=invite.created_by)
        session.add(member)
    else:  # a former staff member, invited again
        member = existing
        member.role = invite.role
        member.is_active = True
        member.deactivated_at = None
        member.created_by = invite.created_by
        # A link left from before (data older than the unlink in deactivate) goes: the
        # member is a lawyer only of the provider this invite names, if any.
        stale = await repo.provider_of_staff(session, member.id)
        if stale is not None and (provider is None or stale.id != provider.id):
            stale.staff_member_id = None
    await session.flush()
    if provider is not None:
        provider.staff_member_id = member.id
    await repo.mark_invite_used(session, invite.id, user_id, now)
    await repo.audit(
        session,
        "staff.joined",
        "staff_member",
        member.id,
        details={"invite_id": invite.id, "role": invite.role},
    )
    owner = await repo.active_owner(session)
    if owner is not None:
        await notifications.enqueue(
            session,
            owner.user_id,
            "staff_joined",
            {"staff_id": member.id},
            f"staff_joined:{invite.id}",
        )
    await session.commit()
    log_event(logger, "staff.joined", staff_id=member.id, invite_id=invite.id, role=invite.role)
    return Joined(member)


# Team
async def team(session: AsyncSession, viewer: StaffMember) -> Sequence[StaffMember]:
    """The OWNER's team list; nobody else's (verifier F8)."""
    if viewer.role != "OWNER" or not viewer.is_active:
        log_event(logger, "staff.role_denied", staff_id=viewer.id, read="team")
        return []
    return await repo.list_active(session)


@dataclass(frozen=True)
class MemberView:
    member: StaffMember
    provider_name: str | None


async def member(session: AsyncSession, viewer: StaffMember, staff_id: int) -> MemberView | None:
    if viewer.role != "OWNER" or not viewer.is_active:
        log_event(logger, "staff.role_denied", staff_id=viewer.id, read="member")
        return None
    found = await repo.get(session, staff_id)
    if found is None or not found.is_active:
        return None
    provider = await repo.provider_of_staff(session, found.id)
    return MemberView(found, None if provider is None else provider.display_name)


async def deactivate(
    session: AsyncSession, owner: StaffMember, staff_id: int, now: datetime
) -> bool:
    """Remove a member's access. A lawyer's services stop taking requests in the same
    transaction. False if not allowed (not the OWNER, the OWNER themself, already gone)."""
    target = await repo.get(session, staff_id, lock=True)
    if not is_owner(owner) or target is None or not target.is_active or target.role == "OWNER":
        await session.commit()
        return False
    target.is_active = False
    target.deactivated_at = now
    stopped: list[int] = []
    provider = await repo.provider_of_staff(session, target.id)
    if provider is not None:
        stopped = await repo.deactivate_services_of_provider(session, provider.id)
        # Cut the link too: only a new lawyer invite for this provider restores it, so a
        # later plain invite does not bring the old cases back (verifier F1).
        provider.staff_member_id = None
    # Tickets referred to them go back to the shared queue: a later invite of the same
    # account must not bring them back (security review, slice 6, F1).
    released = await support_repo.release_assigned(session, target.id)
    await session.flush()
    await repo.audit(
        session,
        "staff.deactivated",
        "staff_member",
        target.id,
        actor_staff_id=owner.id,
        details={
            "services_stopped": len(stopped),
            "provider_unlinked": 0 if provider is None else provider.id,
            "tickets_released": len(released),
        },
    )
    for service_id in stopped:
        await repo.audit(
            session, "service.deactivated", "service", service_id, actor_staff_id=owner.id
        )
    await session.commit()
    log_event(logger, "staff.deactivated", staff_id=target.id, services_stopped=len(stopped))
    return True
