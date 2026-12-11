"""Coherence between PostgreSQL and the object store (contract §2.4)."""

import os
import uuid
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import text

from cupid_api.modules.photos.application.maintenance import (
    MAINTENANCE_LOCK,
    MaintenanceReport,
    run_photo_maintenance,
)
from cupid_api.modules.photos.application.queries import (
    count_ready_photos,
    photo_summaries,
)
from cupid_api.modules.photos.application.service import PhotoService
from tests.identity.conftest import Harness
from tests.photos.conftest import container_of
from tests.photos.helpers import Session, files_under, make_image


async def run(h: Harness, **kw: Any) -> MaintenanceReport:
    c = container_of(h)
    return await run_photo_maintenance(
        h.app.state.sessionmaker, c.storage, c.settings, c.now(), **kw
    )


async def sql(h: Harness, statement: str, **params: Any) -> list[Any]:
    async with h.app.state.sessionmaker() as s:
        result = await s.execute(text(statement), params)
        rows = list(result.all()) if result.returns_rows else []
        await s.commit()
        return rows


def _age(path_root: Any, key: str, seconds: float) -> None:
    for base, _dirs, files in os.walk(path_root / "photos"):
        if os.path.basename(base) == key or key in base:
            for name in [*files, ""]:
                p = os.path.join(base, name) if name else base
                t = os.stat(p).st_mtime - seconds
                os.utime(p, (t, t))


async def test_orphans_are_removed_only_when_old(ana: Session, media_root: Any) -> None:
    c = container_of(ana.h)
    storage = c.storage
    storage.put_atomic("a" * 32, "full", b"x")  # type: ignore[arg-type]
    storage.put_atomic("b" * 32, "full", b"x")  # type: ignore[arg-type]
    real_now = c.now().timestamp()
    old = real_now - 2 * 3600
    for base, _, files in os.walk(media_root / "photos" / "bb"):
        for p in [base, *(os.path.join(base, f) for f in files)]:
            os.utime(p, (old, old))
    for base, _, files in os.walk(media_root / "photos" / "aa"):
        for p in [base, *(os.path.join(base, f) for f in files)]:
            os.utime(p, (real_now - 600, real_now - 600))
    report = await run(ana.h, apply=False)  # `check`: reports, changes nothing
    assert report.orphans_removed == 1
    assert len(files_under(media_root)) == 2
    report = await run(ana.h)
    assert report.orphans_removed == 1
    assert [os.path.basename(os.path.dirname(f)) for f in files_under(media_root)] == ["a" * 32]
    assert (await run(ana.h)).orphans_removed == 0  # idempotent


async def test_commit_failure_after_files_were_written(
    ana: Session, media_root: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Files written, the final transaction fails: the row is `failed`, files are removed."""

    async def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("database went away")

    monkeypatch.setattr(PhotoService, "_finalize", boom)
    r = await ana.reserve()
    done = await ana.put(r.json()["photoId"], make_image())
    assert done.status_code == 500
    assert files_under(media_root) == []  # best-effort cleanup removed them at once
    rows = await sql(ana.h, "SELECT status, failure_code FROM profile_photos")
    assert [(x.status, x.failure_code) for x in rows] == [("failed", "interrupted")]


async def test_commit_failure_and_cleanup_failure_is_recovered_by_maintenance(
    ana: Session, media_root: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("database went away")

    c = container_of(ana.h)
    monkeypatch.setattr(PhotoService, "_finalize", boom)
    monkeypatch.setattr(c.storage, "delete", lambda key: (_ for _ in ()).throw(OSError("busy")))
    r = await ana.reserve()
    assert (await ana.put(r.json()["photoId"], make_image())).status_code == 500
    assert len(files_under(media_root)) == 2  # leftovers
    monkeypatch.undo()
    # failed -> (one TTL) -> deleted -> (grace) -> files and row gone
    ana.h.clock.advance(seconds=c.settings.photo_pending_ttl_seconds + 1)
    first = await run(ana.h)
    assert first.expired_reservations == 1
    assert len(files_under(media_root)) == 2  # still in the grace period
    ana.h.clock.advance(seconds=c.settings.photo_delete_grace_seconds + 1)
    second = await run(ana.h)
    assert second.files_purged == 1
    assert files_under(media_root) == []
    assert await sql(ana.h, "SELECT 1 FROM profile_photos") == []


async def test_ready_row_without_files_is_reconciled(ana: Session, media_root: Any) -> None:
    metas = [await ana.upload(make_image(500 + i * 10, 600)) for i in range(3)]
    key = (
        await sql(ana.h, "SELECT storage_key FROM profile_photos WHERE id = :i", i=metas[0]["id"])
    )[0][0]
    for f in files_under(media_root):
        if key in f:
            os.unlink(f)
    check = await run(ana.h, apply=False)
    assert check.missing_files == 1
    assert (await sql(ana.h, "SELECT count(*) FROM profile_photos WHERE status='ready'"))[0][0] == 3
    report = await run(ana.h)
    assert report.missing_files == 1
    photos = await ana.mine()
    assert [p["id"] for p in photos] == [metas[1]["id"], metas[2]["id"]]
    assert [p["position"] for p in photos] == [0, 1]  # compacted
    assert (await ana.h.client.get(metas[0]["urls"]["full"])).status_code == 404
    assert (await run(ana.h)).missing_files == 0


async def test_restart_in_the_middle_expires_the_reservation(ana: Session, media_root: Any) -> None:
    c = container_of(ana.h)
    pending = (await ana.reserve()).json()["photoId"]
    stuck = (await ana.reserve()).json()["photoId"]
    # a crash while processing leaves `processing` behind
    await sql(ana.h, "UPDATE profile_photos SET status = 'processing' WHERE id = :i", i=stuck)
    assert (await run(ana.h)).expired_reservations == 0  # not old enough yet
    ana.h.clock.advance(seconds=c.settings.photo_pending_ttl_seconds + 5)
    report = await run(ana.h)
    assert (report.expired_reservations, report.interrupted_uploads) == (1, 1)
    rows = {
        str(r.id): r
        for r in await sql(ana.h, "SELECT id, status, failure_code FROM profile_photos")
    }
    assert rows[pending].status == "deleted"
    assert rows[stuck].status == "failed"
    assert rows[stuck].failure_code == "interrupted"
    ana.token = (await ana.h.login()).json()["tokens"]["accessToken"]
    assert (await ana.put(pending, make_image())).status_code == 409  # expired reservation
    assert (await ana.put(stuck, make_image())).status_code == 200  # a failed upload can retry


async def test_deletion_failure_is_retried(
    ana: Session, media_root: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = container_of(ana.h)
    meta = await ana.upload()
    await ana.delete(meta["id"])
    ana.h.clock.advance(seconds=c.settings.photo_delete_grace_seconds + 1)
    real = c.storage.delete
    monkeypatch.setattr(
        c.storage, "delete", lambda key: (_ for _ in ()).throw(PermissionError("no"))
    )
    report = await run(ana.h)
    assert (report.files_purged, report.purge_pending) == (0, 1)
    assert len(files_under(media_root)) == 2
    assert len(await sql(ana.h, "SELECT 1 FROM profile_photos")) == 1  # row kept: retry next time
    monkeypatch.setattr(c.storage, "delete", real)
    report = await run(ana.h)
    assert (report.files_purged, report.purge_pending) == (1, 0)
    assert files_under(media_root) == []
    assert await sql(ana.h, "SELECT 1 FROM profile_photos") == []


async def test_grace_period_is_respected(ana: Session, media_root: Any) -> None:
    meta = await ana.upload()
    await ana.delete(meta["id"])
    assert (await run(ana.h)).files_purged == 0
    assert len(files_under(media_root)) == 2
    ana.h.clock.advance(seconds=container_of(ana.h).settings.photo_delete_grace_seconds + 1)
    assert (await run(ana.h)).files_purged == 1


async def test_only_one_instance_runs_the_maintenance(ana: Session) -> None:
    async with ana.h.app.state.sessionmaker() as holder:
        await holder.execute(
            text("SELECT pg_advisory_xact_lock(:a, :b)"),
            {"a": MAINTENANCE_LOCK[0], "b": MAINTENANCE_LOCK[1]},
        )
        assert (await run(ana.h)).ran is False
        await holder.rollback()
    assert (await run(ana.h)).ran is True


async def test_disabled_account_photos_are_not_served(ana: Session) -> None:
    from cupid_api.modules.identity import maintenance as identity_maintenance

    meta = await ana.upload()
    account_id = uuid.UUID((await sql(ana.h, "SELECT id FROM accounts"))[0][0].hex)
    async with ana.h.app.state.sessionmaker() as s:
        await identity_maintenance.disable_account(s, account_id, ana.h.clock.now())
    assert (await ana.h.client.get(meta["urls"]["full"])).status_code == 404
    async with ana.h.app.state.sessionmaker() as s:
        await identity_maintenance.enable_account(s, account_id, ana.h.clock.now())
    assert (await ana.h.client.get(meta["urls"]["full"])).status_code == 200


async def test_queries_for_profiles(ana: Session, ben: Session) -> None:
    c = container_of(ana.h)
    first = await ana.upload(
        make_image(1000, 1000), crop={"x": 0.1, "y": 0, "width": 0.8, "height": 1}
    )
    second = await ana.upload(make_image(600, 800))
    await ben.upload()
    await ana.reserve()  # pending: not counted
    account_id = (
        await sql(ana.h, "SELECT account_id FROM profile_photos WHERE id = :i", i=first["id"])
    )[0][0]
    async with ana.h.app.state.sessionmaker() as s:
        assert await count_ready_photos(s, account_id) == 2
        summaries = await photo_summaries(s, account_id, c.signer, c.now())
    assert [x.id for x in summaries] == [uuid.UUID(first["id"]), uuid.UUID(second["id"])]
    assert [x.position for x in summaries] == [0, 1]
    assert summaries[0].crop == (0.1, 0.0, 0.8, 1.0)
    assert summaries[1].crop is None
    assert summaries[0].full_url == first["urls"]["full"]
    assert (summaries[1].width, summaries[1].height) == (600, 800)
    assert (await ana.h.client.get(summaries[1].thumb_url)).status_code == 200
    _ = timedelta


def _cli(*args: str, media: Any) -> Any:
    import subprocess
    import sys

    from tests.identity.conftest import TEST_DB

    env = {
        **os.environ,
        "DATABASE_URL": TEST_DB,
        "MEDIA_ROOT": str(media),
        "APP_ENV": "test",
    }
    return subprocess.run(  # noqa: S603 - fixed arguments, test only
        [sys.executable, "-m", "cupid_api.modules.photos.cli", *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


async def test_cli_check_and_maintenance_in_a_fresh_process(ana: Session, media_root: Any) -> None:
    metas = [await ana.upload(make_image(500 + i * 10, 600)) for i in range(2)]
    ok = _cli("check", media=media_root)
    assert ok.returncode == 0, ok.stderr
    assert '"missingFiles": 0' in ok.stdout
    key = (
        await sql(ana.h, "SELECT storage_key FROM profile_photos WHERE id = :i", i=metas[0]["id"])
    )[0][0]
    for f in files_under(media_root):
        if key in f:
            os.unlink(f)
    broken = _cli("check", media=media_root)
    assert broken.returncode == 1
    assert '"missingFiles": 1' in broken.stdout
    assert str(media_root) not in broken.stdout + broken.stderr  # no paths in the output
    fixed = _cli("maintenance", media=media_root)
    assert fixed.returncode == 0, fixed.stderr
    assert [p["id"] for p in await ana.mine()] == [metas[1]["id"]]
