"""Signed photo URLs of recommendations and matches (ADR 0020 §7): every request is re-authorised."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select

from cupid_api.modules.connections.application import matches as match_uc
from cupid_api.modules.connections.application.authorization import authorize_match
from cupid_api.modules.connections.application.views import DeliveredRecommendation
from cupid_api.modules.connections.infrastructure.models import OpportunityModel, ParticipantModel
from cupid_api.modules.connections.presentation import mapping
from tests.connections.factory import (
    Opp,
    conn_ctx,
    decide_as,
    make_opp,
    matched_opp,
    opp_row,
)
from tests.matchmaking.helpers import WEBP, Bed, write_photo_files

pytestmark = pytest.mark.db


async def _urls(bed: Bed, opp: Opp, who: uuid.UUID) -> dict[str, str]:
    """The `full`/`thumb` URLs of the first photo of the person recommended to `who`."""
    async with bed.sm() as s:
        part = await s.scalar(select(ParticipantModel).where(ParticipantModel.id == opp.rec[who]))
        row = await s.scalar(select(OpportunityModel).where(OpportunityModel.id == opp.id))
        assert part is not None and row is not None
        item = DeliveredRecommendation(part, row, opp.other(who), [], False, False, False)
        [rec] = await mapping.to_recommendations(s, conn_ctx(bed), [item], bed.now)
    return {"full": rec.person.photos[0].urls.full, "thumb": rec.person.photos[0].urls.thumb}


async def _match_urls(bed: Bed, who: uuid.UUID, match_id: uuid.UUID) -> dict[str, str]:
    async with bed.sm() as s:
        item = await authorize_match(s, who, match_id, bed.now)
        [card] = await mapping.to_match_summaries(s, conn_ctx(bed), [item], bed.now)
    assert card.person.photo is not None
    return {"full": card.person.photo.urls.full, "thumb": card.person.photo.urls.thumb}


async def _get(bed: Bed, url: str) -> Any:
    return await bed.h.client.get(url)


async def test_a_recommendation_photo_is_served_with_a_short_private_cache(bed: Bed) -> None:
    opp = await make_opp(bed)
    await write_photo_files(bed)
    urls = await _urls(bed, opp, opp.low)
    for variant in ("full", "thumb"):
        r = await _get(bed, urls[variant])
        assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
        assert r.content == WEBP + variant.encode()
        assert r.headers["cache-control"].startswith("private, max-age=")
        assert 0 < int(r.headers["cache-control"].split("=")[1]) <= 600
        assert r.headers["x-content-type-options"] == "nosniff"


async def test_every_failure_is_the_same_404(bed: Bed) -> None:
    opp = await make_opp(bed)
    await write_photo_files(bed)
    url = (await _urls(bed, opp, opp.low))["full"]
    path, query = url.split("?")
    other_handle = path.replace(str(opp.rec[opp.low]), str(opp.rec[opp.high]))
    bad = {
        "tampered signature": f"{path}?{query[:-1]}{'0' if query[-1] != '0' else '1'}",
        "other handle": f"{other_handle}?{query}",
        "other position": path.replace("/0/full", "/1/full") + f"?{query}",
        "other variant": path.replace("/full", "/thumb") + f"?{query}",
        "other side": path.replace("/other/", "/low/") + f"?{query}",
        "matches surface": path.replace("/recommendations/", "/matches/") + f"?{query}",
        "unknown handle": path.replace(str(opp.rec[opp.low]), str(uuid.uuid4())) + f"?{query}",
        "short signature": f"{path}?exp={query.split('&')[0][4:]}&sig=abc",
    }
    bodies = set()
    for label, target in bad.items():
        r = await _get(bed, target)
        assert r.status_code == 404, label
        bodies.add((r.headers["content-type"], r.json()["code"], r.json()["detail"]))
    assert len(bodies) == 1  # nothing tells the failures apart
    assert (await _get(bed, url)).status_code == 200  # the genuine one still works


async def test_an_expired_signature_window_is_404(bed: Bed) -> None:
    opp = await make_opp(bed)
    await write_photo_files(bed)
    url = (await _urls(bed, opp, opp.low))["full"]
    bed.h.clock.advance(minutes=30)  # past the URL's own expiry (the opportunity lives 14 days)
    assert (await _get(bed, url)).status_code == 404


async def test_the_url_never_outlives_the_opportunity(bed: Bed) -> None:
    opp = await make_opp(bed)
    await write_photo_files(bed)
    await bed.sql(
        "UPDATE connection_opportunities SET expires_at = :t WHERE id = :i",
        t=bed.now + timedelta(seconds=90),
        i=opp.id,
    )
    url = (await _urls(bed, opp, opp.low))["full"]
    r = await _get(bed, url)
    assert r.status_code == 200 and int(r.headers["cache-control"].split("=")[1]) <= 90
    bed.h.clock.advance(seconds=100)
    assert (await _get(bed, url)).status_code == 404


async def test_a_closed_opportunity_or_a_disabled_account_stops_the_photos(bed: Bed) -> None:
    opp = await make_opp(bed)
    await write_photo_files(bed)
    url = (await _urls(bed, opp, opp.low))["full"]
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=opp.high)
    assert (await _get(bed, url)).status_code == 404
    await bed.sql("UPDATE accounts SET status = 'active' WHERE id = :a", a=opp.high)
    assert (await _get(bed, url)).status_code == 200
    await bed.sql(
        "UPDATE connection_opportunities SET status = 'closed', close_reason = 'invalidated',"
        " closed_at = now() WHERE id = :i",
        i=opp.id,
    )
    assert (await _get(bed, url)).status_code == 404


async def test_a_replaced_or_removed_photo_invalidates_the_old_url(bed: Bed) -> None:
    opp = await make_opp(bed)
    await write_photo_files(bed)
    url = (await _urls(bed, opp, opp.low))["full"]
    # The person replaces the photo at that position: the signature is bound to the photo id.
    await bed.sql(
        "UPDATE profile_photos SET id = gen_random_uuid() WHERE account_id = :a AND position = 0",
        a=opp.high,
    )
    assert (await _get(bed, url)).status_code == 404
    await bed.sql("DELETE FROM profile_photos WHERE account_id = :a", a=opp.high)
    assert (await _get(bed, url)).status_code == 404


async def test_the_recommended_persons_own_photo_is_the_only_one_reachable(bed: Bed) -> None:
    opp = await make_opp(bed)
    await write_photo_files(bed)
    mine = (await _urls(bed, opp, opp.low))["full"]
    theirs = (await _urls(bed, opp, opp.high))["full"]
    assert mine != theirs
    assert (await _get(bed, mine)).status_code == 200  # `low` is shown the photo of `high`
    assert (await _get(bed, theirs)).status_code == 200  # `high` is shown the photo of `low`
    # Different bytes are never swapped: the photo behind each URL is the OTHER person's.
    async with bed.sm() as s:
        from cupid_api.modules.photos.application.queries import ready_photo_id_at

        high_photo = await ready_photo_id_at(s, opp.high, 0)
    assert str(high_photo) not in mine and str(high_photo) not in theirs  # ids never in URLs


async def test_match_photos_follow_the_match_state(bed: Bed) -> None:
    opp, match_id = await matched_opp(bed)
    await write_photo_files(bed)
    url = (await _match_urls(bed, opp.low, match_id))["full"]
    assert "/matches/" in url
    r = await _get(bed, url)
    assert r.status_code == 200 and r.content == WEBP + b"full"
    side = "high" if "/high/" in url else "low"
    swapped = url.replace(f"/{side}/", "/low/" if side == "high" else "/high/")
    assert (await _get(bed, swapped)).status_code == 404  # another member's photo: other signature
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=opp.high)
    assert (await _get(bed, url)).status_code == 404
    await bed.sql("UPDATE accounts SET status = 'active' WHERE id = :a", a=opp.high)
    assert (await _get(bed, url)).status_code == 200
    async with bed.sm() as s:
        await match_uc.end_match(s, conn_ctx(bed), opp.low, match_id, uuid.uuid4(), bed.now)
    assert (await _get(bed, url)).status_code == 404  # finished: no more photos


async def test_a_recommendation_url_cannot_be_used_as_a_match_url(bed: Bed) -> None:
    opp = await make_opp(bed)
    await decide_as(bed, opp, opp.low)
    await write_photo_files(bed)
    url = (await _urls(bed, opp, opp.low))["full"]
    assert (await opp_row(bed, opp.id)).status == "open"
    assert (await _get(bed, url)).status_code == 200
    assert (await _get(bed, url.replace("/recommendations/", "/matches/"))).status_code == 404
