"""Photo URLs of recommendations and matches are re-authorised by the safety policy on EVERY
request: a URL signed (or cached by the app) before a block, a restriction or a suspension stops
serving at once, and comes back only where the policy allows it again."""

import uuid
from typing import Any

import pytest
from sqlalchemy import select

from cupid_api.modules.connections.application.authorization import authorize_match
from cupid_api.modules.connections.application.views import DeliveredRecommendation
from cupid_api.modules.connections.infrastructure.models import OpportunityModel, ParticipantModel
from cupid_api.modules.connections.presentation import mapping
from cupid_api.modules.safety.domain.vocabulary import RestrictionKind
from tests.connections.factory import Opp, conn_ctx, make_opp, matched_opp
from tests.matchmaking.helpers import Bed, write_photo_files
from tests.safety.helpers import block_by_account, lift, restrict

pytestmark = pytest.mark.db


async def _rec_url(bed: Bed, opp: Opp, who: uuid.UUID) -> str:
    async with bed.sm() as s:
        part = await s.scalar(select(ParticipantModel).where(ParticipantModel.id == opp.rec[who]))
        row = await s.scalar(select(OpportunityModel).where(OpportunityModel.id == opp.id))
        assert part is not None and row is not None
        item = DeliveredRecommendation(part, row, opp.other(who), [], False, False, False)
        [rec] = await mapping.to_recommendations(s, conn_ctx(bed), [item], bed.now)
    return rec.person.photos[0].urls.full


async def _match_url(bed: Bed, who: uuid.UUID, match_id: uuid.UUID) -> str:
    async with bed.sm() as s:
        item = await authorize_match(s, who, match_id, bed.now)
        [card] = await mapping.to_match_summaries(s, conn_ctx(bed), [item], bed.now)
    assert card.person.photo is not None
    return card.person.photo.urls.full


async def _status(bed: Bed, url: str) -> int:
    r: Any = await bed.h.client.get(url)
    return int(r.status_code)


async def test_recommendation_photo_stops_after_a_block_in_either_direction(bed: Bed) -> None:
    opp = await make_opp(bed)
    await write_photo_files(bed)
    mine, theirs = await _rec_url(bed, opp, opp.low), await _rec_url(bed, opp, opp.high)
    assert await _status(bed, mine) == 200 and await _status(bed, theirs) == 200
    await block_by_account(bed, opp.low, opp.high)
    assert await _status(bed, mine) == 404 and await _status(bed, theirs) == 404


async def test_recommendation_photo_pauses_with_a_discover_restriction_and_returns(
    bed: Bed,
) -> None:
    opp = await make_opp(bed)
    await write_photo_files(bed)
    url = await _rec_url(bed, opp, opp.low)
    rid = await restrict(bed, opp.high, RestrictionKind.DISCOVER)
    assert await _status(bed, url) == 404
    assert await lift(bed, rid)
    assert await _status(bed, url) == 200


async def test_match_photo_follows_the_contact_capability_and_dies_with_a_block(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    await write_photo_files(bed)
    url = await _match_url(bed, opp.low, match_id)
    assert await _status(bed, url) == 200
    rid = await restrict(bed, opp.high, RestrictionKind.CONTACT)
    assert await _status(bed, url) == 404
    assert await lift(bed, rid)
    assert await _status(bed, url) == 200
    await block_by_account(bed, opp.high, opp.low)
    assert await _status(bed, url) == 404
    suspended = await restrict(bed, opp.low, RestrictionKind.SUSPENSION)
    assert await _status(bed, url) == 404
    assert suspended
