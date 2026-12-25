"""HTTP routes: identity, IDOR, pagination, counters, preferences, devices, privacy."""

import logging
import uuid

import pytest

from tests.matchmaking.helpers import Bed, json_keys
from tests.notifications.db.helpers import (
    call,
    deliveries,
    devices,
    do_dispatch,
    do_process,
    events,
    fake,
    nctx,
    notes,
    queue_job,
    register,
    set_prefs,
    token,
    user,
)

pytestmark = pytest.mark.db

U = "00000000-0000-0000-0000-000000000000"
ROUTES = [
    ("GET", "/me/notifications"),
    ("GET", "/me/notifications/unread-count"),
    ("GET", f"/me/notifications/{U}"),
    ("PUT", f"/me/notifications/{U}/read"),
    ("PUT", "/me/notifications/read-all"),
    ("GET", "/me/notification-preferences"),
    ("PUT", "/me/notification-preferences"),
    ("PUT", "/me/notification-preferences/pause"),
    ("PUT", "/me/devices"),
    ("GET", "/me/devices"),
    ("PATCH", f"/me/devices/{U}"),
    ("DELETE", f"/me/devices/{U}"),
    ("GET", "/admin/notifications/stats"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_every_route_requires_a_token(bed: Bed, method: str, path: str) -> None:
    r = await bed.h.client.request(method, f"/api/v1{path}", json={})
    assert r.status_code == 401


async def test_pending_requirements_answer_403(bed: Bed) -> None:
    result = await bed.h.signup("nueva@example.com")  # no age declared
    headers = {"Authorization": f"Bearer {result['tokens']['accessToken']}"}
    r = await bed.h.client.get("/api/v1/me/notifications", headers=headers)
    assert r.status_code == 403


async def test_no_route_creates_notifications(bed: Bed) -> None:
    ana = await user(bed, "ana")
    for method, path in (("POST", "/me/notifications"), ("POST", "/me/notification-preferences")):
        r = await call(ana, method, path, {"kind": "match.new"})
        assert r.status_code in (404, 405)
    assert await notes(bed) == [] and await events(bed) == []


async def test_stats_need_an_admin(bed: Bed) -> None:
    ana = await user(bed, "ana")
    assert (await call(ana, "GET", "/admin/notifications/stats")).status_code == 403


async def _seed(bed: Bed, who: uuid.UUID, n: int) -> None:
    for _ in range(n):
        bed.h.clock.advance(seconds=1)
        await queue_job(bed, who, "account.new_login")
    await do_process(bed)


async def test_list_pagination_counter_and_read(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await _seed(bed, ana.id, 5)
    first = (await call(ana, "GET", "/me/notifications?limit=2")).json()
    assert len(first["items"]) == 2 and first["unreadCount"] == 5 and not first["unreadCapped"]
    seen = [i["id"] for i in first["items"]]
    cursor = first["nextCursor"]
    while cursor:
        page = (await call(ana, "GET", f"/me/notifications?limit=2&cursor={cursor}")).json()
        seen += [i["id"] for i in page["items"]]
        cursor = page["nextCursor"]
    assert len(seen) == len(set(seen)) == 5
    item = first["items"][0]
    assert item["title"] == "Nuevo inicio de sesión en tu cuenta" and item["targetAvailable"]
    assert item["target"] == {"kind": "account_sessions", "ref": None}
    for bad in ("zzz", "bm9wZQ", "!!!"):
        r = await call(ana, "GET", f"/me/notifications?cursor={bad}")
        assert r.status_code == 422 and r.json()["code"] == "invalid_cursor"
    read = await call(ana, "PUT", f"/me/notifications/{seen[0]}/read")
    again = await call(ana, "PUT", f"/me/notifications/{seen[0]}/read")
    assert read.json()["readAt"] == again.json()["readAt"] is not None
    count = (await call(ana, "GET", "/me/notifications/unread-count")).json()
    assert count == {"unreadCount": 4, "unreadCapped": False}
    r = await call(ana, "PUT", "/me/notifications/read-all", {"upTo": "2000-01-01T00:00:00Z"})
    assert r.json()["updated"] == 0
    r = await call(ana, "PUT", "/me/notifications/read-all", {})
    assert r.json() == {"updated": 4, "unreadCount": 0, "unreadCapped": False}


async def test_counter_is_capped(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await bed.sql(
        "INSERT INTO notifications (id, account_id, kind, category, priority, target_kind,"
        " created_at, updated_at) SELECT gen_random_uuid(), :a, 'account.new_login', 'account',"
        " 'critical', 'none', :t, :t FROM generate_series(1, 150)",
        a=ana.id,
        t=bed.now,
    )
    count = (await call(ana, "GET", "/me/notifications/unread-count")).json()
    assert count == {"unreadCount": 99, "unreadCapped": True}


async def test_other_peoples_notifications_and_devices_are_404(bed: Bed) -> None:
    ana, eve = await user(bed, "ana"), await user(bed, "eve")
    await _seed(bed, ana.id, 1)
    device = await register(ana, "a")
    nid = (await notes(bed, ana.id))[0].id
    for method, path, body in (
        ("GET", f"/me/notifications/{nid}", None),
        ("PUT", f"/me/notifications/{nid}/read", None),
        ("PATCH", f"/me/devices/{device['id']}", {"pushEnabled": False}),
        ("DELETE", f"/me/devices/{device['id']}", None),
    ):
        r = await call(eve, method, path, body)
        unknown = await call(eve, method, path.replace(str(nid), U).replace(device["id"], U), body)
        assert r.status_code == unknown.status_code == 404
        assert r.json()["code"] == unknown.json()["code"]
    assert (await call(eve, "GET", "/me/notifications")).json()["items"] == []
    assert (await call(eve, "GET", "/me/devices")).json()["items"] == []
    assert (await devices(bed, ana.id))[0].push_enabled
    assert (await notes(bed, ana.id))[0].read_at is None


async def test_suspended_sees_only_account_notices(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await queue_job(bed, ana.id, "reputation.badge", params={"name": "Buen ojo"})
    await queue_job(bed, ana.id, "moderation.notice", params={"family": "warning"})
    await do_process(bed)
    await bed.sql(
        "INSERT INTO account_restrictions (id, account_id, kind, status, starts_at,"
        " policy_version) VALUES (gen_random_uuid(), :a, 'suspension', 'active', :t, 'test')",
        a=ana.id,
        t=bed.now,
    )
    page = (await call(ana, "GET", "/me/notifications")).json()
    assert [i["kind"] for i in page["items"]] == ["moderation.notice"] and page["unreadCount"] == 1
    hidden = (await notes(bed, ana.id, "reputation.badge"))[0].id
    assert (await call(ana, "GET", f"/me/notifications/{hidden}")).status_code == 404


async def test_expired_and_unavailable_targets(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await queue_job(bed, ana.id, "reputation.ranking_top")
    await do_process(bed)
    await bed.sql(
        "INSERT INTO notifications (id, account_id, kind, category, priority, target_kind,"
        " target_ref, created_at, updated_at) VALUES (gen_random_uuid(), :a, 'match.new',"
        " 'matches', 'high', 'connection', :r, :t, :t)",
        a=ana.id,
        r=str(uuid.uuid4()),
        t=bed.now,
    )
    bed.h.clock.advance(days=8)
    await bed.h.login("ana@example.com")
    r = await bed.h.login("ana@example.com")
    ana.token = r.json()["tokens"]["accessToken"]
    items = {i["kind"]: i for i in (await call(ana, "GET", "/me/notifications")).json()["items"]}
    assert items["reputation.ranking_top"]["expired"]
    assert not items["reputation.ranking_top"]["targetAvailable"]
    assert not items["match.new"]["targetAvailable"] and not items["match.new"]["expired"]


async def test_preferences_defaults_versions_and_validation(bed: Bed) -> None:
    ana = await user(bed, "ana")
    prefs = (await call(ana, "GET", "/me/notification-preferences")).json()
    assert prefs["version"] == 1 and prefs["pushMode"] == "generic"
    by_category = {c["category"]: c for c in prefs["categories"]}
    assert by_category["messages"]["inApp"] is False
    assert not by_category["account"]["inAppConfigurable"]
    updated = await set_prefs(
        ana,
        categories=[
            {"category": "account", "inApp": False, "push": False},
            {"category": "messages", "inApp": True},
        ],
    )
    by_category = {c["category"]: c for c in updated["categories"]}
    assert updated["version"] == 2
    assert by_category["account"] == {
        "category": "account",
        "inApp": True,
        "push": False,
        "inAppConfigurable": False,
        "pushConfigurable": True,
    }
    assert by_category["messages"]["inApp"] is False
    r = await call(ana, "PUT", "/me/notification-preferences", {"expectedVersion": 1})
    assert r.status_code == 409 and r.json()["code"] == "version_conflict"
    quiet = {"enabled": True, "start": "23:00", "end": "07:00", "timeZone": "Mars/Base"}
    r = await call(
        ana, "PUT", "/me/notification-preferences", {"expectedVersion": 2, "quietHours": quiet}
    )
    assert r.status_code == 422 and r.json()["code"] == "invalid_time_zone"
    r = await call(ana, "PUT", "/me/notification-preferences/pause", {"hours": 8})
    assert r.json()["pausedUntil"] is not None
    r = await call(ana, "PUT", "/me/notification-preferences/pause", {"hours": 0})
    assert r.json()["pausedUntil"] is None
    r = await call(ana, "PUT", "/me/notification-preferences/pause", {"hours": 3})
    assert r.status_code == 422


async def test_devices_register_list_patch_delete_and_never_return_tokens(
    bed: Bed, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    ana = await user(bed, "ana")
    first = await register(ana, "a")
    assert (await register(ana, "a"))["id"] == first["id"]  # refresh, not a duplicate
    await register(ana, "b")
    listed = (await call(ana, "GET", "/me/devices")).json()
    assert listed["pushAvailable"] and len(listed["items"]) == 2
    assert all(i["current"] and i["status"] == "active" for i in listed["items"])
    r = await call(ana, "PATCH", f"/me/devices/{first['id']}", {"token": token("c")})
    assert r.status_code == 200
    r = await call(ana, "PATCH", f"/me/devices/{first['id']}", {"pushEnabled": False})
    assert r.json()["pushEnabled"] is False
    r = await call(ana, "PATCH", f"/me/devices/{first['id']}", {"token": "nonsense-token"})
    assert r.status_code == 422 and r.json()["code"] == "invalid_token"
    r = await call(
        ana,
        "PUT",
        "/me/devices",
        {"token": "nonsense-token", "platform": "ios", "permission": "granted"},
    )
    assert r.status_code == 422
    everything = (await call(ana, "GET", "/me/devices")).json()
    assert "token" not in json_keys(everything) and "PushToken" not in str(everything)
    assert (await call(ana, "DELETE", f"/me/devices/{first['id']}")).status_code == 204
    assert len(await devices(bed, ana.id)) == 1
    assert "PushToken" not in caplog.text


async def test_the_same_token_moves_to_the_latest_account(bed: Bed) -> None:
    ana, ben = await user(bed, "ana"), await user(bed, "ben")
    await register(ana, "a")
    await queue_job(bed, ana.id, "account.new_login")
    await do_process(bed)
    moved = await register(ben, "a")
    assert await devices(bed, ana.id) == []
    assert [str(d.id) for d in await devices(bed, ben.id)] == [moved["id"]]
    assert (await deliveries(bed, ana.id))[0].status == "cancelled"
    await do_dispatch(bed)
    assert fake(bed).sent == []


async def test_at_most_ten_active_devices(bed: Bed) -> None:
    ana = await user(bed, "ana")
    for letter in "abcdefghijkl":
        bed.h.clock.advance(seconds=1)
        await register(ana, letter)
    rows = await devices(bed, ana.id)
    assert len([d for d in rows if d.status == "active"]) == 10
    assert [d.status for d in rows][:2] == ["stale", "stale"]


async def test_without_provider_the_center_works_and_nothing_is_sent(bed: Bed) -> None:
    ana = await user(bed, "ana")
    await register(ana, "a")
    nctx(bed).provider = None
    await queue_job(bed, ana.id, "account.new_login")
    await do_process(bed)
    assert len(await notes(bed, ana.id)) == 1 and await deliveries(bed) == []
    assert (await call(ana, "GET", "/me/devices")).json()["pushAvailable"] is False
