"""Assignment-bound media: HMAC over assignment|slot|position|variant|exp|photo, re-checked in the
database on every request; every failure is the same 404; never a third party's photo."""

import uuid
from datetime import date, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from cupid_api.modules.profiles.domain.catalog import PhotoVariant
from tests.matchmaking.helpers import WEBP, ApiUser, Bed, write_photo_files

pytestmark = pytest.mark.db


async def _setup(bed: Bed) -> tuple[ApiUser, dict[str, Any], list[uuid.UUID]]:
    people = [
        await bed.person("Ana", photos=2, born=date(1992, 1, 1)),
        await bed.person("Beto", gender="man", genders=("woman",), photos=1, born=date(1991, 1, 1)),
    ]
    await bed.generate()
    await write_photo_files(bed)
    cupid = await bed.api_user()
    item = (await cupid.request(1)).json()["items"][0]
    return cupid, item, people


def _urls(item: dict[str, Any]) -> list[str]:
    return [
        url
        for member in (item["first"], item["second"])
        for photo in member["photos"]
        for url in (photo["urls"]["full"], photo["urls"]["thumb"])
    ]


async def test_signed_urls_serve_the_photo_with_private_short_cache(bed: Bed) -> None:
    cupid, item, _ = await _setup(bed)
    assert len(_urls(item)) == 6  # (2 + 1 photos) x (full, thumb)
    for url in _urls(item):
        assert url.startswith(f"/api/v1/media/assignments/{item['id']}/")
        r = await bed.h.client.get(url)  # no Authorization header: it is an <img> URL
        assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
        assert r.content.startswith(WEBP)
        cache = r.headers["cache-control"]
        assert cache.startswith("private, max-age=")
        assert 0 < int(cache.split("=")[1]) <= 900
        assert r.headers["x-content-type-options"] == "nosniff"
    full = next(u for u in _urls(item) if "/full?" in u)
    thumb = full.replace("/full?", "/thumb?")
    assert (await bed.h.client.get(thumb)).status_code == 404  # signed for `full` only
    assert cupid


async def test_url_lifetime_never_exceeds_the_assignment(bed: Bed) -> None:
    _, item, _ = await _setup(bed)
    from datetime import datetime

    exp = datetime.fromisoformat(item["mediaExpiresAt"])
    assert exp <= datetime.fromisoformat(item["expiresAt"])
    query = parse_qs(urlsplit(_urls(item)[0]).query)
    assert int(query["exp"][0]) == int(exp.timestamp())


@pytest.mark.parametrize(
    "tamper",
    [
        lambda u: u[:-1] + ("0" if u[-1] != "0" else "1"),  # bad signature
        lambda u: u.replace("exp=", "exp=9"),  # altered expiry
        lambda u: u.replace("/full?", "/thumb?"),  # other variant
        lambda u: u.replace("/first/", "/second/"),  # other slot
        lambda u: u.replace("/0/full", "/1/full"),  # other position
        lambda u: u.split("sig=")[0] + "sig=" + "a" * 64,
    ],
)
async def test_any_tampering_is_the_same_404(bed: Bed, tamper: Any) -> None:
    _, item, _ = await _setup(bed)
    url = item["first"]["photos"][0]["urls"]["full"]
    good = await bed.h.client.get(url)
    bad = await bed.h.client.get(tamper(url))
    assert good.status_code == 200
    assert bad.status_code == 404
    assert bad.json()["code"] == "assignment_not_found"
    unknown = await bed.h.client.get(url.replace(item["id"], str(uuid.uuid4())))
    assert unknown.status_code == 404
    assert (unknown.json()["code"], unknown.json()["detail"]) == (
        bad.json()["code"],
        bad.json()["detail"],
    )


async def test_failures_do_not_reveal_what_failed(bed: Bed) -> None:
    _, item, _ = await _setup(bed)
    url = item["first"]["photos"][0]["urls"]["full"]
    forged = url.split("sig=")[0] + "sig=" + "b" * 64
    unknown = url.replace(item["id"], str(uuid.uuid4()))
    a, b = await bed.h.client.get(forged), await bed.h.client.get(unknown)
    assert a.status_code == b.status_code == 404
    assert a.json()["detail"] == b.json()["detail"] and a.json()["code"] == b.json()["code"]


async def test_the_photo_signature_of_the_profile_route_does_not_open_assignment_urls(
    bed: Bed,
) -> None:
    _, item, people = await _setup(bed)
    photos = bed.h.app.state.photos
    row = (
        await bed.sql(
            "SELECT id FROM profile_photos WHERE account_id = :a AND position = 0", a=people[0]
        )
    )[0]
    own = photos.signer.sign(
        row.id, PhotoVariant.FULL, bed.now
    )  # /api/v1/media/photos/{id}/full?...
    exp = parse_qs(urlsplit(own).query)
    base = item["first"]["photos"][0]["urls"]["full"].split("?")[0]
    r = await bed.h.client.get(f"{base}?exp={exp['exp'][0]}&sig={exp['sig'][0]}")
    assert r.status_code == 404
    # ...and the assignment signature does not open the profile route either.
    sig = parse_qs(urlsplit(item["first"]["photos"][0]["urls"]["full"]).query)
    r2 = await bed.h.client.get(
        f"/api/v1/media/photos/{row.id}/full?exp={sig['exp'][0]}&sig={sig['sig'][0]}"
    )
    assert r2.status_code == 404


@pytest.mark.parametrize(
    "closing", ["expired", "released", "invalidated_pair", "disabled", "photo_deleted", "role"]
)
async def test_media_stops_when_the_assignment_or_the_photo_is_gone(bed: Bed, closing: str) -> None:
    cupid, item, people = await _setup(bed)
    url = item["first"]["photos"][0]["urls"]["full"]
    other = item["second"]["photos"][0]["urls"]["full"]
    assert (await bed.h.client.get(url)).status_code == 200
    first_id = (
        await bed.sql(
            "SELECT p.account_low, p.account_high FROM matchmaking_assignments a"
            " JOIN matchmaking_pairs p ON p.id = a.pair_id WHERE a.id = :a",
            a=item["id"],
        )
    )[0]
    if closing == "expired":
        await bed.sql(
            "UPDATE matchmaking_assignments SET expires_at = :t", t=bed.now - timedelta(seconds=1)
        )
    elif closing == "released":
        r = await cupid.post(f"/cupid/assignments/{item['id']}/preview-skip")
        assert r.status_code == 204
    elif closing == "invalidated_pair":
        await bed.sql("UPDATE matchmaking_pairs SET status = 'invalidated', invalid_reason = 'x'")
    elif closing == "disabled":
        # Whoever owns the `first` photo of this assignment is disabled: that URL stops working.
        from cupid_api.modules.matchmaking.application.assignment import slot_order

        first, _second = slot_order(
            uuid.UUID(item["id"]), first_id.account_low, first_id.account_high
        )
        await bed.sql("UPDATE accounts SET status = 'disabled' WHERE id = :a", a=first)
    elif closing == "photo_deleted":
        await bed.sql(
            "UPDATE profile_photos SET status = 'deleted', position = NULL, deleted_at = now()"
        )
    elif closing == "role":
        pass
    r = await bed.h.client.get(url)
    if closing == "role":
        assert r.status_code == 200
        return
    assert r.status_code == 404
    if closing in ("expired", "released", "invalidated_pair", "photo_deleted"):
        assert (await bed.h.client.get(other)).status_code == 404
    assert people


async def test_a_replaced_photo_invalidates_the_old_url(bed: Bed) -> None:
    _, item, _ = await _setup(bed)
    url = item["first"]["photos"][0]["urls"]["full"]
    assert (await bed.h.client.get(url)).status_code == 200
    # The person replaced that photo: same position, new photo id -> the signature no longer fits.
    await bed.sql(
        "UPDATE profile_photos SET id = gen_random_uuid() WHERE position = 0 AND account_id IN"
        " (SELECT account_id FROM profile_photos)"
    )
    assert (await bed.h.client.get(url)).status_code == 404


async def test_missing_file_is_the_same_404(bed: Bed) -> None:
    _, item, _ = await _setup(bed)
    url = item["first"]["photos"][0]["urls"]["full"]
    storage = bed.h.app.state.photos.storage
    for key in [r.storage_key for r in await bed.sql("SELECT storage_key FROM profile_photos")]:
        storage.delete(key)
    assert (await bed.h.client.get(url)).status_code == 404


async def test_a_pair_never_serves_photos_of_people_outside_it(bed: Bed) -> None:
    """Slots map to the two members only; a position without a ready photo is a 404."""
    _, item, people = await _setup(bed)
    stranger = await bed.person("Extraña", photos=3)
    await write_photo_files(bed)
    base = item["first"]["photos"][0]["urls"]["full"]
    # Positions 3-5 do not exist for the pair's members, whatever the signature.
    for position in (3, 4, 5):
        r = await bed.h.client.get(base.replace("/0/full", f"/{position}/full"))
        assert r.status_code == 404
    r = await bed.h.client.get(base.replace("/first/", "/third/"))
    assert r.status_code == 422 or r.status_code == 404
    assert stranger and people
