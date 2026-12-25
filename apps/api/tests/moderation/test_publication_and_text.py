"""Photo publication policy (ADR 0023), public-text validation and the static panel."""

from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from cupid_api.core.config import Settings
from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from cupid_api.modules.photos.application.queries import (
    configure_publication_policy,
    count_ready_photos,
    count_ready_photos_many,
    publication_policy,
    read_ready_variant,
    ready_photo_id_at,
    ready_photo_refs_many,
)
from cupid_api.modules.profiles.domain.catalog import PhotoVariant
from cupid_api.modules.profiles.domain.text_rules import contains_link_or_email
from tests.identity.conftest import HarnessFactory
from tests.moderation.conftest import A, World, make_case
from tests.settings_helpers import DEV_TEST_SECRET

P = "/api/v1/me/profile"


async def _patch(world: World, user_token: str, body: dict[str, Any]) -> Any:
    return await world.h.client.patch(
        P, json=body, headers={"Authorization": f"Bearer {user_token}"}
    )


@pytest.mark.parametrize(
    "text",
    [
        "mira https://ejemplo.org/yo",
        "HTTP://x.y",
        "visita www.ejemplo.es",
        "escríbeme a nombre@correo.com",
        "nombre @ correo.com",
        "bit.ly/abc123",
    ],
)
def test_links_and_emails_are_detected(text: str) -> None:
    assert contains_link_or_email(text)


@pytest.mark.parametrize(
    "text",
    ["Me gusta el café.", "Trabajo en una start-up de e.mail", "Nací en 1990 @ las 5", "", None],
)
def test_ordinary_text_passes(text: str | None) -> None:
    assert not contains_link_or_email(text)


async def test_profile_rejects_links_in_public_texts(world: World) -> None:
    ben = await world.user("ben")
    for body, field in (
        ({"about": {"bio": "mi web https://ejemplo.org"}}, "about.bio"),
        ({"about": {"bio": "ok", "occupation": "escribe a x@y.com"}}, "about.occupation"),
        (
            {"prompts": [{"questionId": "sunday", "answer": "www.ejemplo.es"}]},
            "prompts[0].answer",
        ),
    ):
        r = await _patch(world, ben.token, body)
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "profile_text_not_allowed" and r.json()["field"] == field
    ok = await _patch(world, ben.token, {"basics": {"firstName": "Ben"}, "about": {"bio": "Hola."}})
    assert ok.status_code == 200


async def _photo_id(world: World, account: object) -> object:
    from sqlalchemy import text

    async with world.h.app.state.sessionmaker() as s:
        return await s.scalar(
            text("SELECT id FROM profile_photos WHERE account_id = :a"), {"a": account}
        )


async def test_post_review_shows_unreviewed_photos_to_others(world: World) -> None:
    ben = await world.user("ben")
    await ben.photos.upload()
    assert publication_policy() == "post_review"
    async with world.h.app.state.sessionmaker() as s:
        assert await count_ready_photos(s, ben.id) == 1
        assert await ready_photo_id_at(s, ben.id, 0) is not None


async def test_pre_review_hides_everything_but_approved(world: World) -> None:
    ben = await world.user("ben")
    meta = await ben.photos.upload()
    mod = await world.staff("mod", AdminRole.MODERATOR)
    configure_publication_policy("pre_review")
    storage = world.h.app.state.photos.storage
    async with world.h.app.state.sessionmaker() as s:
        assert await count_ready_photos(s, ben.id) == 0
        assert await count_ready_photos_many(s, [ben.id]) == {}
        assert await ready_photo_refs_many(s, [ben.id]) == {}
        assert await ready_photo_id_at(s, ben.id, 0) is None
        assert await read_ready_variant(s, storage, ben.id, 0, PhotoVariant.THUMB) is None
    assert (await ben.photos.mine())[0]["moderationStatus"] == "not_reviewed"  # owner still sees it
    assert (
        await mod.post(f"{A}/photos/{meta['id']}/review", {"status": "approved"})
    ).status_code == 200
    async with world.h.app.state.sessionmaker() as s:
        assert await count_ready_photos(s, ben.id) == 1
        assert await read_ready_variant(s, storage, ben.id, 0, PhotoVariant.THUMB) is not None
    for hidden in ("rejected", "needs_review"):
        await mod.post(f"{A}/photos/{meta['id']}/review", {"status": hidden})
        async with world.h.app.state.sessionmaker() as s:
            assert await count_ready_photos(s, ben.id) == 0, hidden


async def test_visibility_changes_are_published_to_the_candidate_hub(world: World) -> None:
    published: list[tuple[object, str]] = []

    async def listener(session: object, account: object, reason: str) -> None:
        published.append((account, reason))

    world.h.app.state.account_changes.listeners.append(listener)
    ben = await world.user("ben")
    meta = await ben.photos.upload()
    published.clear()
    mod = await world.staff("mod", AdminRole.MODERATOR)
    await mod.post(f"{A}/photos/{meta['id']}/review", {"status": "approved"})  # still visible
    assert published == []
    await mod.post(f"{A}/photos/{meta['id']}/review", {"status": "rejected"})  # visibility lost
    assert published == [(ben.id, "photos")]


async def test_held_photo_files_survive_maintenance_after_deletion(world: World) -> None:
    from cupid_api.modules.photos.application.maintenance import run_photo_maintenance
    from tests.moderation.conftest import sql

    case = await make_case(world, "harassment")
    meta = await case.subject.photos.upload()
    await sql(world, "UPDATE profile_photos SET moderation_hold_until = now() + interval '30 days'")
    assert (await case.subject.photos.delete(meta["id"])).status_code == 204
    c = world.h.app.state.photos
    now = world.h.clock.now()
    await run_photo_maintenance(
        world.h.app.state.sessionmaker, c.storage, c.settings, now, grace_seconds=0
    )
    assert len(await sql(world, "SELECT 1 FROM profile_photos")) == 1  # held: not purged
    await sql(world, "UPDATE profile_photos SET moderation_hold_until = NULL")
    await run_photo_maintenance(
        world.h.app.state.sessionmaker, c.storage, c.settings, now, grace_seconds=0
    )
    assert len(await sql(world, "SELECT 1 FROM profile_photos")) == 0


def test_deployed_environments_require_pre_review() -> None:
    base: dict[str, Any] = {
        "database_url": SecretStr("postgresql+psycopg://cupid:Strong-Secret-1@db.internal/cupid"),
        "auth_token_secret": SecretStr("x" * 40),
        "email_backend": "smtp",
        "smtp_host": "localhost",
        "password_hash_memory_cost_kib": 19456,
        "password_hash_time_cost": 2,
        "media_root": "/var/media",
        "auth_cookie_secure": True,
    }
    for env in ("staging", "production"):
        with pytest.raises(ValueError, match="pre_review"):
            Settings(app_env=env, photo_publication_policy="post_review", **base)
        ok = Settings(app_env=env, **base)
        assert ok.photo_publication_policy == "pre_review"
        assert ok.admin_panel_enabled is False
        assert (
            "staging" in ok.admin_mfa_enforced_envs and "production" in ok.admin_mfa_enforced_envs
        )
    dev = Settings(app_env="development", auth_token_secret=DEV_TEST_SECRET)
    assert dev.admin_panel_enabled is True and dev.photo_publication_policy == "post_review"
    assert (
        Settings(
            app_env="development", auth_token_secret=DEV_TEST_SECRET, admin_panel_enabled=False
        ).admin_panel_enabled
        is False
    )


async def test_panel_is_served_with_strict_headers_only_when_enabled(
    make_harness: HarnessFactory,
    tmp_path: Path,
) -> None:
    panel = tmp_path / "panel"
    panel.mkdir()
    (panel / "index.html").write_text("<!doctype html><title>panel</title>")
    on = make_harness(admin_panel_dir=panel, admin_panel_enabled=True, media_root=tmp_path / "m")
    r = await on.get("/admin/")
    assert r.status_code == 200 and "panel" in r.text
    csp = r.headers["content-security-policy"]
    assert (
        "default-src 'self'" in csp
        and "frame-ancestors 'none'" in csp
        and "script-src 'self'" in csp
    )
    assert r.headers["cache-control"] == "no-store" and r.headers["x-frame-options"] == "DENY"
    assert (await on.get("/admin/../secret")).status_code in (404, 400)
    off = make_harness(admin_panel_dir=panel, admin_panel_enabled=False, media_root=tmp_path / "m2")
    assert (await off.get("/admin/")).status_code == 404
