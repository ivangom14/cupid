"""What Cupids SEE of a person, as raw facts (Phase 6, contract §5.4; ADR 0018).

The ONLY way `evaluations` reads profiles/photos. It returns `PresentationFacts` for the
server-side material-change check (they are hashed into a fingerprint straight away and the text
is never stored). Reuses the batched queries of `profiles` and `photos`; no N+1, nothing is
written, nothing here leaves the server.
"""

import uuid
from collections.abc import Collection

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.evaluations.domain.model import PresentationFacts
from cupid_api.modules.photos.application.queries import ready_photo_refs_many
from cupid_api.modules.profiles.application.matchmaking_facts import load_profiles


async def presentation_facts_many(
    session: AsyncSession, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, PresentationFacts]:
    """Presentation of many people (two profile queries + one photo query). People without a
    profile are absent; ready photos come in display order (position 0 = main photo)."""
    wanted = list(set(ids))
    if not wanted:
        return {}
    profiles = await load_profiles(session, wanted, with_photo_counts=False)
    photos = await ready_photo_refs_many(session, list(profiles))
    out: dict[uuid.UUID, PresentationFacts] = {}
    for account_id, profile in profiles.items():
        about = profile.about
        out[account_id] = PresentationFacts(
            photo_ids=tuple(str(p.id) for p in photos.get(account_id, [])),
            bio=about.bio or "",
            tags=frozenset(
                [
                    *(i.value for i in about.interests),
                    *(i.value for i in about.lifestyle),
                    *(i.value for i in about.traits),
                ]
            ),
            prompts=tuple(p.answer for p in profile.prompts),
            locality_id=profile.basics.city.id if profile.basics.city is not None else None,
        )
    return out
