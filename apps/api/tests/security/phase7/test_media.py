"""Phase 7 review — photo URLs of recommendations and connections: another surface's signature,
expired signatures, ended/expired/disabled situations, tampering. Unauthenticated route, so every
failure must be the very same 404."""

import json
import uuid
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.matchmaking.helpers import Bed, write_photo_files
from tests.security.phase7.helpers import Trio, decide, expire_now, op, trio

pytestmark = pytest.mark.db


async def _rec_url(t: Trio, who: Any, rec: str, variant: str = "full") -> str:
    r = await who.get(f"/recommendations/{rec}")
    assert r.status_code == 200, r.text
    url: str = r.json()["person"]["photos"][0]["urls"][variant]
    return url


async def _match_url(who: Any, match_id: str) -> str:
    r = await who.get(f"/matches/{match_id}")
    assert r.status_code == 200, r.text
    url: str = r.json()["person"]["photos"][0]["urls"]["full"]
    return url


async def _get(bed: Bed, url: str) -> Any:
    return await bed.h.client.get(url)


async def _match(t: Trio) -> str:
    await decide(t.ana, t.rec_ana)
    return str((await decide(t.ben, t.rec_ben)).json()["matchId"])


async def test_a_signature_of_another_surface_never_opens_a_connection_photo(bed: Bed) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    url = await _rec_url(t, t.ana, t.rec_ana)
    assert (await _get(bed, url)).status_code == 200
    parts = urlsplit(url)
    query = parts.query
    photo_id = await bed.scalar(
        "SELECT id FROM profile_photos WHERE account_id = :a AND position = 0", a=t.ben.id
    )
    foreign = {
        "profile photo surface": f"/api/v1/media/photos/{photo_id}/full?{query}",
        "assignment surface": f"/api/v1/media/assignments/{uuid.uuid4()}/first/0/full?{query}",
        "matches surface": parts.path.replace("/recommendations/", "/matches/") + f"?{query}",
        "unsigned": parts.path,
        "empty signature": f"{parts.path}?exp={parse_qs(query)['exp'][0]}&sig=",
        "no exp": f"{parts.path}?sig={parse_qs(query)['sig'][0]}",
    }
    statuses = {}
    for label, target in foreign.items():
        statuses[label] = (await _get(bed, target)).status_code
    assert statuses["profile photo surface"] == 404
    assert statuses["assignment surface"] == 404
    assert statuses["matches surface"] == 404
    assert statuses["empty signature"] == 404
    assert statuses["unsigned"] == 422 and statuses["no exp"] == 422  # shape errors, no information


async def test_a_signature_from_the_profile_surface_is_not_a_connection_signature(bed: Bed) -> None:
    """The /me/photos listing signs `/media/photos` URLs with another key; they must not open the
    connection route even when the path is rewritten."""
    t = await trio(bed)
    await write_photo_files(bed)
    listing = await t.ben.get("/me/photos")
    assert listing.status_code == 200
    photo = listing.json()["items"][0] if isinstance(listing.json(), dict) else listing.json()[0]
    own_url = str(photo["urls"]["full"])
    parts = urlsplit(own_url)
    rec_path = urlsplit(await _rec_url(t, t.ana, t.rec_ana)).path
    r = await _get(bed, f"{rec_path}?{parts.query}")
    assert r.status_code == 404


async def test_tampering_with_exp_or_the_signature_is_the_same_404(bed: Bed) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    url = await _rec_url(t, t.ana, t.rec_ana)
    parts = urlsplit(url)
    q = parse_qs(parts.query)
    exp, sig = int(q["exp"][0]), q["sig"][0]
    variants = [
        f"{parts.path}?exp={exp + 100000}&sig={sig}",  # extend the life
        f"{parts.path}?exp={exp - 1}&sig={sig}",
        f"{parts.path}?exp={exp}&sig={sig[::-1]}",
        f"{parts.path}?exp={exp}&sig={sig}x",
        f"{parts.path}?exp=0&sig={sig}",
        f"{parts.path}?exp=-5&sig={sig}",
    ]
    bodies = set()
    for target in variants:
        r = await _get(bed, target)
        assert r.status_code == 404, target
        bodies.add(
            json.dumps(
                {k: v for k, v in r.json().items() if k not in ("requestId", "instance")},
                sort_keys=True,
            )
        )
    assert len(bodies) == 1  # nothing tells the failures apart
    for target in (
        parts.path.replace("/0/", "/6/") + f"?{parts.query}",
        parts.path.replace("/0/", "/..%2f0/") + f"?{parts.query}",
        parts.path.replace("/full", "/huge") + f"?{parts.query}",
    ):
        assert (await _get(bed, target)).status_code in (404, 422)  # never 200 / 500
    assert (await _get(bed, url)).status_code == 200
    # Informational (no impact): the hex MAC is compared case-insensitively, the same MAC.
    assert (await _get(bed, f"{parts.path}?exp={exp}&sig={sig.upper()}")).status_code == 200


async def test_the_signature_expires_with_the_clock_and_never_outlives_the_recommendation(
    bed: Bed,
) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    url = await _rec_url(t, t.ana, t.rec_ana)
    thumb = await _rec_url(t, t.ana, t.rec_ana, "thumb")
    assert (await _get(bed, thumb)).status_code == 200
    await expire_now(bed, t.opp)  # the opportunity's time is up; the signature itself is not
    assert (await _get(bed, url)).status_code == 404
    assert (await _get(bed, thumb)).status_code == 404


async def test_a_signature_window_closes_after_ten_minutes(bed: Bed) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    url = await _rec_url(t, t.ana, t.rec_ana)
    bed.h.clock.advance(minutes=11)
    assert (await _get(bed, url)).status_code == 404


async def test_a_recommendation_url_stops_working_once_the_opportunity_is_matched(
    bed: Bed,
) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    url = await _rec_url(t, t.ana, t.rec_ana)
    assert (await _get(bed, url)).status_code == 200
    await _match(t)
    assert (await _get(bed, url)).status_code == 404  # the opportunity is no longer open


async def test_match_photos_follow_the_connection_state(bed: Bed) -> None:
    t = await trio(bed)
    await write_photo_files(bed)
    match_id = await _match(t)
    url_ana = await _match_url(t.ana, match_id)
    url_ben = await _match_url(t.ben, match_id)
    assert url_ana != url_ben  # each member's URL shows the OTHER person
    assert (await _get(bed, url_ana)).status_code == 200
    assert (await _get(bed, url_ben)).status_code == 200
    # Disabled account: unreachable, and back when re-enabled (state untouched).
    await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=t.ben.id)
    assert (await _get(bed, url_ana)).status_code == 404
    await bed.sql("UPDATE accounts SET status = 'active' WHERE id = :a", a=t.ben.id)
    assert (await _get(bed, url_ana)).status_code == 200
    # Ended by either side: no photo for anyone, at once, with the old signatures.
    assert (await t.ben.post(f"/matches/{match_id}/end", op())).status_code == 201
    assert (await _get(bed, url_ana)).status_code == 404
    assert (await _get(bed, url_ben)).status_code == 404
    # No new signature is minted for an ended match.
    detail = await t.ana.get(f"/matches/{match_id}")
    assert detail.json()["status"] == "ended" and not detail.json().get("person")


async def test_recommendation_urls_carry_no_identifier_of_an_account_or_a_photo(bed: Bed) -> None:
    t = await trio(bed)
    url = await _rec_url(t, t.ana, t.rec_ana)
    other_photo = await bed.scalar(
        "SELECT id FROM profile_photos WHERE account_id = :a AND position = 0", a=t.ben.id
    )
    for secret in (
        str(t.ben.id),
        str(t.ana.id),
        str(other_photo),
        str(t.opp.id),
        str(t.opp.pair_id),
    ):
        assert secret not in url
    assert t.rec_ana in url  # the caller's own handle is the only identifier
