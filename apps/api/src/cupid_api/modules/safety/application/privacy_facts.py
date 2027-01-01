"""The requester's blocks and the restrictions applied to them (Phase 15).

Never who was blocked, nor blocks made against the requester.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.privacy_facts import capped
from cupid_api.modules.safety.infrastructure.models import AccountRestrictionModel, UserBlockModel


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    blocks, cut_blocks = await capped(
        session,
        sa.select(UserBlockModel.created_at, UserBlockModel.lifted_at)
        .where(UserBlockModel.blocker_id == account_id)
        .order_by(UserBlockModel.created_at),
    )
    r = AccountRestrictionModel
    restrictions, cut_restrictions = await capped(
        session,
        sa.select(r).where(r.account_id == account_id).order_by(r.created_at, r.id),
    )
    return {
        "blocksMade": [{"createdAt": b.created_at, "liftedAt": b.lifted_at} for b in blocks],
        "restrictions": [
            {
                "kind": x.kind,
                "status": x.status,
                "preventive": x.preventive,
                "startsAt": x.starts_at,
                "endsAt": x.ends_at,
                "revokedAt": x.revoked_at,
            }
            for x in restrictions
        ],
        "truncated": cut_blocks or cut_restrictions,
    }
