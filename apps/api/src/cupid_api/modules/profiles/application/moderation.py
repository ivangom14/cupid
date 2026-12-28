"""Profile operations for the moderation module (Phase 8, ADR 0023). Nothing here commits.

`remove_field` empties ONE public text field (first name, bio or occupation) and
records a notice the owner sees until they rewrite it. The evidence keeps the reported text. Only
profiles writes `profiles` and `profile_moderation_notices`.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.account_changes import AccountChangeHub
from cupid_api.modules.moderation.infrastructure.models import ProfileModerationNoticeModel as N
from cupid_api.modules.profiles.infrastructure.models import ProfileModel


@dataclass(frozen=True, slots=True)
class FieldNotice:
    field: str
    created_at: datetime


async def snapshot(session: AsyncSession, account_id: uuid.UUID) -> dict[str, Any] | None:
    """Minimal copy of the reportable TEXT fields + the profile version (no birth date, no
    gender, no location, no preferences). None when the account has no profile."""
    row = await session.get(ProfileModel, account_id)
    if row is None:
        return None
    return {
        "profileVersion": row.version,
        "firstName": row.first_name,
        "bio": row.bio,
        "occupation": row.occupation,
    }


async def remove_field(
    session: AsyncSession,
    account_id: uuid.UUID,
    field: str,
    action_id: uuid.UUID | None,
    now: datetime,
    *,
    changes: AccountChangeHub | None = None,
) -> bool:
    """Empty the field and open a notice. False if there was nothing to remove."""
    row = await session.get(ProfileModel, account_id, with_for_update=True)
    if row is None:
        return False
    removed = False
    if field == "first_name":
        removed = row.first_name is not None
        row.first_name = None
    elif field == "bio":
        removed = bool(row.bio)
        row.bio = ""
    elif field == "occupation":
        removed = row.occupation is not None
        row.occupation = None
    if not removed:
        return False
    row.version = row.version + 1
    row.updated_at = now
    already = await session.scalar(
        sa.select(N.id).where(N.account_id == account_id, N.field == field, N.cleared_at.is_(None))
    )
    if already is None:
        session.add(N(account_id=account_id, field=field, action_id=action_id, created_at=now))
    await session.flush()
    if changes is not None:
        await changes.publish(session, account_id, "profile")
    return True


async def open_notices(session: AsyncSession, account_id: uuid.UUID) -> list[FieldNotice]:
    rows = await session.execute(
        sa.select(N.field, N.created_at)
        .where(N.account_id == account_id, N.cleared_at.is_(None))
        .order_by(N.created_at)
    )
    return [FieldNotice(r[0], r[1]) for r in rows.all()]


async def clear_rewritten_notices(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> None:
    """The owner wrote the field again: the notice goes away (called inside the profile write)."""
    notices = (
        await session.execute(
            sa.select(N.id, N.field).where(N.account_id == account_id, N.cleared_at.is_(None))
        )
    ).all()
    if not notices:
        return
    current = await snapshot(session, account_id) or {}
    done: list[uuid.UUID] = [
        notice_id
        for notice_id, field in notices
        if current.get({"first_name": "firstName"}.get(field, field))
    ]
    if done:
        await session.execute(sa.update(N).where(N.id.in_(done)).values(cleared_at=now))
