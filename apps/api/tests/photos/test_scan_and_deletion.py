"""Phase 15: content scanning hold and the deletion receipt status of photo files."""

import uuid
from dataclasses import replace
from typing import Any

from sqlalchemy import text

from cupid_api.core.content_scan import FAKE_IMAGE_MARKER, DisabledScanner, FakeScanner
from cupid_api.modules.photos.application import moderation
from cupid_api.modules.photos.application.maintenance import run_photo_maintenance
from cupid_api.modules.photos.application.ports import ProcessedImage
from cupid_api.modules.photos.application.queries import count_ready_photos
from tests.identity.conftest import PASSWORD, Harness
from tests.photos.conftest import container_of
from tests.photos.helpers import Session, files_under

W = "/api/v1/account-deletion"


class Marking:
    """Processor double: appends the fake scanner's marker to the processed image."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner

    async def process(self, data: bytes, mime: str) -> ProcessedImage:
        processed: ProcessedImage = await self.inner.process(data, mime)
        return replace(processed, full=processed.full + FAKE_IMAGE_MARKER)


async def account_of(session: Session) -> uuid.UUID:
    r = await session.h.get("/api/v1/account", token=session.token)
    return uuid.UUID(r.json()["id"])


async def visible(h: Harness, account: uuid.UUID) -> int:
    async with h.app.state.sessionmaker() as s:
        return await count_ready_photos(s, account)


async def test_scanner_is_disabled_by_default(ana: Session) -> None:
    c = container_of(ana.h)
    assert isinstance(c.scanner, DisabledScanner)
    c.processor = Marking(c.processor)
    meta = await ana.upload()
    assert meta["moderationStatus"] == "not_reviewed"


async def test_flagged_photo_waits_hidden_in_the_review_queue(ana: Session) -> None:
    c = container_of(ana.h)
    c.scanner = FakeScanner()
    clean = await ana.upload()
    assert clean["moderationStatus"] == "not_reviewed"
    c.processor = Marking(c.processor)
    flagged = await ana.upload()
    assert flagged["moderationStatus"] == "needs_review"
    account = await account_of(ana)
    assert await visible(ana.h, account) == 1  # post_review: only the clean one
    async with ana.h.app.state.sessionmaker() as s:
        queue = [str(r[0]) for r in await moderation.review_queue(s, None, 10)]
        assert set(queue) == {clean["id"], flagged["id"]}
        assert await moderation.count_review_queue(s) == 2
        # A moderator's escalation leaves the queue, as before.
        await moderation.set_moderation_status(
            s, uuid.UUID(clean["id"]), "needs_review", ana.h.clock.now()
        )
        await s.commit()
        assert [str(r[0]) for r in await moderation.review_queue(s, None, 10)] == [flagged["id"]]


async def test_a_failing_scanner_holds_the_photo(ana: Session) -> None:
    class Broken(FakeScanner):
        async def scan_image(self, data: bytes, *, content_type: str) -> Any:
            raise RuntimeError("boom")

    container_of(ana.h).scanner = Broken()
    assert (await ana.upload())["moderationStatus"] == "needs_review"


async def test_web_deletion_removes_files_and_tracks_pending_cleanup(
    ana: Session, media_root: Any
) -> None:
    await ana.upload()
    assert len(files_under(media_root)) == 2
    c = container_of(ana.h)
    real_delete = c.storage.delete

    def failing(key: str) -> None:
        raise PermissionError("disk says no")

    c.storage.delete = failing  # type: ignore[method-assign]
    h = ana.h
    assert (await h.post(f"{W}/requests", {"email": "ana@example.com"})).status_code == 202
    code = h.mails_to("ana@example.com")[-1].body.split(": ")[1][:6]
    done = await h.post(f"{W}/confirm", {"email": "ana@example.com", "code": code, "confirm": True})
    assert done.json()["status"] == "storage_pending", done.text
    receipt = {"receiptToken": done.json()["receiptToken"]}
    assert (await h.post(f"{W}/status", receipt)).json()["status"] == "storage_pending"
    c.storage.delete = real_delete  # type: ignore[method-assign]
    await run_photo_maintenance(
        h.app.state.sessionmaker, c.storage, c.settings, c.now(), grace_seconds=0
    )
    assert files_under(media_root) == []
    assert (await h.post(f"{W}/status", receipt)).json()["status"] == "completed"
    async with h.app.state.sessionmaker() as s:
        assert (await s.execute(text("SELECT count(*) FROM profile_photos"))).scalar_one() == 0


async def test_app_deletion_receipt_completed(ana: Session, media_root: Any) -> None:
    await ana.upload()
    r = await ana.h.post(
        "/api/v1/account/deletion",
        {"password": PASSWORD, "confirm": "DELETE"},
        token=ana.token,
    )
    status = await ana.h.post(f"{W}/status", {"receiptToken": r.json()["receiptToken"]})
    assert status.json()["status"] == "completed"
    assert files_under(media_root) == []


async def test_held_evidence_is_not_reported_as_pending_cleanup(
    ana: Session, media_root: Any
) -> None:
    """Second security review (Phase 15): a photo held as moderation evidence must not show up as
    `storage_pending` in the receipt (it would reveal a case to its subject)."""
    await ana.upload()
    h = ana.h
    async with h.app.state.sessionmaker() as s:
        await s.execute(
            text("UPDATE profile_photos SET moderation_hold_until = now() + interval '30 days'")
        )
        await s.commit()
    assert (await h.post(f"{W}/requests", {"email": "ana@example.com"})).status_code == 202
    code = h.mails_to("ana@example.com")[-1].body.split(": ")[1][:6]
    done = await h.post(f"{W}/confirm", {"email": "ana@example.com", "code": code, "confirm": True})
    assert done.json()["status"] == "completed", done.text
    receipt = {"receiptToken": done.json()["receiptToken"]}
    assert (await h.post(f"{W}/status", receipt)).json()["status"] == "completed"
    assert len(files_under(media_root)) == 2  # the evidence is still kept until its hold ends
