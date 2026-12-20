"""No message content in logs: successes, validation errors, unhandled 500s, notifier failures."""

import logging
import uuid
from typing import Any

import pytest

from cupid_api.modules.chat.application import messages
from cupid_api.modules.chat.bootstrap import attach_notifier
from tests.chat.helpers import connected, send
from tests.matchmaking.helpers import Bed

pytestmark = pytest.mark.db
MARK = "ZZ-MARCADOR-PRIVADO-ZZ"


class Exploding:
    async def message_created(self, ref: Any, message: Any) -> None:
        raise RuntimeError("fallo del notificador")

    async def read_updated(self, ref: Any, reader_id: uuid.UUID, up_to: int, unread: int) -> None:
        raise RuntimeError("fallo del notificador")


async def test_message_text_never_reaches_the_logs(
    bed: Bed, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana, ben, conv = await connected(bed)
    caplog.set_level(logging.DEBUG)
    attach_notifier(bed.h.app, Exploding())
    path = f"/conversations/{conv}/messages"
    ok = await send(ana, conv, f"hola {MARK}")
    assert ok.status_code == 201
    assert (await send(ana, conv, f"{MARK} " + "a" * 2100)).status_code == 422  # too long
    assert (await ana.post(path, {"clientMessageId": "no", "body": MARK})).status_code == 422
    assert (
        await ana.post(path, {"clientMessageId": str(uuid.uuid4()), "body": {"x": MARK}})
    ).status_code == 422
    assert (
        await ana.post(path, {"clientMessageId": str(uuid.uuid4()), "body": MARK, "extra": MARK})
    ).status_code == 422
    assert (await send(ana, conv, "x" * 9000 + MARK)).status_code == 422
    cid = uuid.uuid4()
    await send(ana, conv, f"uno {MARK}", cid)
    assert (await send(ana, conv, f"otro {MARK}", cid)).status_code == 409
    await ben.get(path)

    async def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("fallo inesperado")

    monkeypatch.setattr(messages, "_send_in_transaction", boom)
    bed.h.client._transport.raise_app_exceptions = False  # type: ignore[attr-defined]
    crashed = await send(ana, conv, f"cae {MARK}")
    assert crashed.status_code == 500 and MARK not in crashed.text
    assert caplog.records, "logging was not captured"
    assert any(r.levelno >= logging.ERROR for r in caplog.records)  # the 500 and the notifier
    rendered = "\n".join(
        f"{r.getMessage()} {r.exc_text or ''} {getattr(r, 'extra', '')} {r.__dict__}"
        for r in caplog.records
    )
    assert MARK not in rendered and MARK not in caplog.text
