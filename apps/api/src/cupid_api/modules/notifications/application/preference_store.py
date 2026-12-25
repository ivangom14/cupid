"""Stored preferences -> domain `Preferences` (no row = the defaults)."""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.notifications.domain.policy import QuietHours
from cupid_api.modules.notifications.domain.preferences import (
    DEFAULT_QUIET,
    Preferences,
    normalize_choices,
)
from cupid_api.modules.notifications.domain.rendering import PushMode
from cupid_api.modules.notifications.infrastructure.models import PreferenceModel


@dataclass(frozen=True, slots=True)
class Stored:
    prefs: Preferences
    version: int
    paused_until: datetime | None

    def paused(self, now: datetime) -> bool:
        return self.paused_until is not None and self.paused_until > now


DEFAULT_STORED = Stored(Preferences(), 1, None)


def from_row(row: PreferenceModel) -> Stored:
    return Stored(
        Preferences(
            choices=normalize_choices(row.choices),
            push_mode=PushMode(row.push_mode),
            quiet=QuietHours(row.quiet_enabled, row.quiet_start, row.quiet_end, row.time_zone),
        ),
        row.version,
        row.paused_until,
    )


def default_values(account_id: uuid.UUID, now: datetime) -> dict[str, object]:
    return {
        "account_id": account_id,
        "version": 1,
        "push_mode": PushMode.GENERIC.value,
        "choices": {},
        "quiet_enabled": False,
        "quiet_start": DEFAULT_QUIET.start,
        "quiet_end": DEFAULT_QUIET.end,
        "time_zone": DEFAULT_QUIET.time_zone,
        "updated_at": now,
    }


async def load_many(
    session: AsyncSession, account_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, Stored]:
    wanted = list(set(account_ids))
    out = {a: DEFAULT_STORED for a in wanted}
    if wanted:
        rows = await session.scalars(
            sa.select(PreferenceModel)
            .where(PreferenceModel.account_id.in_(wanted))
            .execution_options(populate_existing=True)
        )
        for row in rows.all():
            out[row.account_id] = from_row(row)
    return out


async def load(session: AsyncSession, account_id: uuid.UUID) -> Stored:
    return (await load_many(session, [account_id]))[account_id]
