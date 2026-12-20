"""Projection of safety rows to wire schemas (Phase 8). Names come live from the profile."""

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.profiles.application.matchmaking_facts import load_profiles
from cupid_api.modules.safety.domain.content import (
    CONTENT_VERSION,
    DRAFT_NOTICE,
    EMERGENCY_NOTICE,
    HELP_LINES,
    NORMS,
    TIPS,
)
from cupid_api.modules.safety.domain.vocabulary import BlockSource
from cupid_api.modules.safety.infrastructure.models import UserBlockModel
from cupid_api.modules.safety.presentation import schemas as s


async def to_block_outs(session: AsyncSession, rows: Sequence[UserBlockModel]) -> list[s.BlockOut]:
    """First name of each blocked person (one query); `null` if they have no profile any more.
    Never the account id, never a photo."""
    ids: set[uuid.UUID] = {r.blocked_id for r in rows}
    profiles = await load_profiles(session, ids, with_photo_counts=False) if ids else {}
    out: list[s.BlockOut] = []
    for row in rows:
        profile = profiles.get(row.blocked_id)
        name = profile.basics.first_name if profile is not None else None
        out.append(
            s.BlockOut(
                id=row.id,
                created_at=row.created_at,
                person=s.BlockedPerson(first_name=name or None),
                source=BlockSource(row.source),
            )
        )
    return out


def to_center() -> s.SafetyCenter:
    return s.SafetyCenter(
        version=CONTENT_VERSION,
        draft=True,
        draft_notice=DRAFT_NOTICE,
        norms=[s.CenterNorm(id=n.id, title=n.title, body=n.body) for n in NORMS],
        tips=[s.CenterNorm(id=t.id, title=t.title, body=t.body) for t in TIPS],
        help_lines=[
            s.CenterHelpLine(
                id=h.id, title=h.title, body=h.body, phone=h.phone, emergency=h.emergency
            )
            for h in HELP_LINES
        ],
        emergency_notice=EMERGENCY_NOTICE,
    )
