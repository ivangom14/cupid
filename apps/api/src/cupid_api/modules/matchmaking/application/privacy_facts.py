"""Matchmaking in the export (Phase 15): nothing internal leaves; only an explanatory note.

Candidate index, pairs, affinity scores, exposure counters and assignments are internal
prioritisation data about several people; the index only mirrors the profile and preferences,
which are exported by `profiles`.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.matchmaking.infrastructure.models import CandidateModel


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    indexed = await session.scalar(
        sa.select(sa.exists().where(CandidateModel.account_id == account_id))
    )
    return {
        "inCandidateIndex": bool(indexed),
        "note": (
            "No se exportan los datos internos de priorización (afinidad, exposición, parejas "
            "candidatas y asignaciones): afectan a varias personas. El índice interno solo "
            "reproduce tu perfil y preferencias, incluidos en «profiles»."
        ),
    }
