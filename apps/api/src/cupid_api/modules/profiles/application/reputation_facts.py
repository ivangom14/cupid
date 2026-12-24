"""Read-only facts of profiles for the reputation module (Phase 10, contract 10 §2.2).

The ONLY profile datum the ranking may show is the first name (never photos, surname or any
sentimental data), and only of an ACTIVE account that keeps a ready Cupid profile.
"""

import uuid
from collections.abc import Collection
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.facts import account_facts_many
from cupid_api.modules.profiles.application.matchmaking_facts import load_profiles
from cupid_api.modules.profiles.domain.rules import compute_completeness


async def cupid_first_names(
    session: AsyncSession, ids: Collection[uuid.UUID], today: date
) -> dict[uuid.UUID, str]:
    """First name per account; accounts that are not an active, ready Cupid are absent."""
    profiles = await load_profiles(session, ids, with_photo_counts=False)
    accounts = await account_facts_many(session, list(profiles))
    out: dict[uuid.UUID, str] = {}
    for account_id, profile in profiles.items():
        account = accounts.get(account_id)
        if account is None or not account.active or not profile.roles.cupid:
            continue
        profile.basics.birth_date = account.birth_date
        first_name = profile.basics.first_name
        if first_name and compute_completeness(profile, today).cupid_ready:
            out[account_id] = first_name
    return out
