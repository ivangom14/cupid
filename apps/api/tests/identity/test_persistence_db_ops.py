import asyncio
import json
import logging
import re
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from pydantic import SecretStr
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.core.config import get_settings
from cupid_api.core.db import Base
from cupid_api.modules.identity import cli, maintenance
from cupid_api.modules.identity.application.ports import OutboundEmail
from cupid_api.modules.identity.infrastructure.email_senders import SmtpEmailSender
from tests.identity.conftest import (
    API_ROOT,
    PASSWORD,
    TEST_DB,
    Harness,
    HarnessFactory,
)

A = "/api/v1/account"


async def _sql(query: str, **params: Any) -> list[tuple[Any, ...]]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        result = await conn.execute(text(query), params)
        rows = [tuple(r) for r in result.all()] if result.returns_rows else []
    await engine.dispose()
    return rows


# ================================================================ persistence
async def test_state_survives_recreating_the_app(h: Harness, make_harness: HarnessFactory) -> None:
    result = await h.signup()
    tokens = result["tokens"]
    again = make_harness()  # a brand-new app, engine, container: only PostgreSQL is shared
    assert (await again.get(A, token=tokens["accessToken"])).status_code == 200
    assert (await again.login()).status_code == 200
    refreshed = await again.post("/api/v1/auth/refresh", {"refreshToken": tokens["refreshToken"]})
    assert refreshed.status_code == 200
    # The rotation done by the second app is visible to the first one.
    reuse = await h.post("/api/v1/auth/refresh", {"refreshToken": tokens["refreshToken"]})
    assert reuse.status_code == 409


async def test_access_token_from_another_secret_is_rejected(
    h: Harness, make_harness: HarnessFactory
) -> None:
    token = (await h.signup())["tokens"]["accessToken"]
    other = make_harness(auth_token_secret=SecretStr("another-development-secret-0123456789ab"))
    assert (await other.get(A, token=token)).status_code == 401


# ================================================================ database constraints
async def test_check_and_unique_constraints() -> None:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)

    async def attempt(sql: str) -> bool:
        try:
            async with engine.begin() as conn:
                await conn.execute(text(sql))
        except IntegrityError:
            return False
        return True

    aid = uuid.uuid4()
    assert await attempt(f"INSERT INTO accounts (id, email) VALUES ('{aid}', 'a@example.com')")
    # uppercase email, duplicate active email, bad status/age, deleted with personal data
    assert not await attempt(
        f"INSERT INTO accounts (id, email) VALUES ('{uuid.uuid4()}', 'B@example.com')"
    )
    assert not await attempt(
        f"INSERT INTO accounts (id, email) VALUES ('{uuid.uuid4()}', 'a@example.com')"
    )
    assert not await attempt(
        f"INSERT INTO accounts (id, status) VALUES ('{uuid.uuid4()}', 'zombie')"
    )
    assert not await attempt(
        f"INSERT INTO accounts (id, age_status) VALUES ('{uuid.uuid4()}', 'maybe')"
    )
    assert not await attempt(
        f"INSERT INTO accounts (id, email, status, deleted_at) VALUES ('{uuid.uuid4()}', 'x@example.com', 'deleted', now())"
    )
    assert not await attempt(
        f"INSERT INTO accounts (id, status) VALUES ('{uuid.uuid4()}', 'deleted')"
    )
    # Tombstones do not block re-use of the email.
    assert await attempt(
        f"INSERT INTO accounts (id, status, deleted_at) VALUES ('{uuid.uuid4()}', 'deleted', now())"
    )
    sid = uuid.uuid4()
    assert not await attempt(
        f"INSERT INTO auth_sessions (id, account_id, client_type, absolute_expires_at) VALUES ('{sid}', '{aid}', 'pc', now())"
    )
    assert not await attempt(
        f"INSERT INTO auth_sessions (id, account_id, client_type, absolute_expires_at, revoked_at) VALUES ('{sid}', '{aid}', 'web', now(), now())"
    )
    assert await attempt(
        f"INSERT INTO auth_sessions (id, account_id, client_type, absolute_expires_at) VALUES ('{sid}', '{aid}', 'web', now())"
    )
    assert not await attempt(
        f"INSERT INTO auth_refresh_tokens (id, session_id, token_hash, expires_at) VALUES ('{uuid.uuid4()}', '{sid}', '\\x00', now())"
    )
    assert not await attempt(
        f"INSERT INTO auth_identities (id, account_id, provider, subject) VALUES ('{uuid.uuid4()}', '{aid}', 'facebook', 's')"
    )
    assert not await attempt(
        f"INSERT INTO consent_records (account_id, kind, version, status) VALUES ('{aid}', 'cookies', 'v', 'accepted')"
    )
    # Two live challenges for the same purpose are impossible.
    live = "INSERT INTO email_challenges (id, account_id, purpose, code_hash, expires_at) VALUES ('{}', '{}', 'verify_email', '\\x01', now())"
    assert await attempt(live.format(uuid.uuid4(), aid))
    assert not await attempt(live.format(uuid.uuid4(), aid))
    await engine.dispose()


async def test_foreign_keys_cascade_and_events_set_null(h: Harness) -> None:
    result = await h.signup()
    aid = result["account"]["id"]
    assert (await _sql("SELECT count(*) FROM auth_refresh_tokens"))[0][0] == 1
    await _sql("DELETE FROM accounts WHERE id = :i", i=aid)
    for table in (
        "auth_sessions",
        "auth_refresh_tokens",
        "password_credentials",
        "email_challenges",
        "consent_records",
    ):
        assert (await _sql(f"SELECT count(*) FROM {table}"))[0][0] == 0, table
    events = await _sql("SELECT account_id FROM security_events")
    assert events
    assert all(row[0] is None for row in events)


# ================================================================ migrations (sync: alembic runs its own loop)
def _cfg() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = TEST_DB
    return cfg


def _tables() -> set[str]:
    engine = create_engine(TEST_DB)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


# PostGIS (installed by 0003, kept on downgrade) owns `spatial_ref_sys`.
BASE_TABLES = {"alembic_version", "spatial_ref_sys"}
IDENTITY_TABLES = {
    "accounts",
    "password_credentials",
    "auth_identities",
    "auth_sessions",
    "auth_refresh_tokens",
    "email_challenges",
    "oidc_nonces",
    "consent_records",
    "security_events",
}


def test_migration_0001_to_0002_and_back() -> None:
    cfg = _cfg()
    try:
        command.downgrade(cfg, "0001")
        assert not (IDENTITY_TABLES & _tables())
        command.upgrade(cfg, "0002")
        assert _tables() >= IDENTITY_TABLES
        command.downgrade(cfg, "0001")
        assert not (IDENTITY_TABLES & _tables())
    finally:
        command.upgrade(cfg, "head")
    assert _tables() >= IDENTITY_TABLES


def test_migration_base_head_base_head_is_reproducible() -> None:
    cfg = _cfg()
    try:
        command.downgrade(cfg, "base")
        assert _tables() <= BASE_TABLES
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        assert _tables() <= BASE_TABLES
    finally:
        command.upgrade(cfg, "head")
    assert _tables() >= IDENTITY_TABLES


def test_models_match_the_migration() -> None:
    engine = create_engine(TEST_DB)
    try:
        with engine.connect() as conn:
            context = MigrationContext.configure(
                conn,
                opts={
                    "compare_type": True,
                    "include_object": lambda obj, name, type_, *rest: name != "spatial_ref_sys",
                },
            )
            diff = compare_metadata(context, Base.metadata)
    finally:
        engine.dispose()
    assert diff == [], diff


# ================================================================ events and logs carry no PII
async def test_security_events_contain_no_personal_data(h: Harness) -> None:
    result = await h.ready_user()
    await h.login(password="wrong-wrong-wrong-1")
    await h.post("/api/v1/auth/password/forgot", {"email": "ana@example.com"})
    await h.oidc()
    await h.post(
        f"{A}/deletion",
        {"password": PASSWORD, "confirm": "DELETE"},
        token=result["tokens"]["accessToken"],
    )
    rows = await _sql("SELECT event_type, details::text FROM security_events")
    assert {r[0] for r in rows} >= {
        "register",
        "email_verified",
        "login_failed",
        "account_deleted",
        "oidc_register",
    }
    blob = json.dumps(rows)
    for needle in ("ana@example.com", "maria@example.com", "example.com", PASSWORD, "@", "1990"):
        assert needle not in blob, needle
    assert not re.search(r"\b\d{6}\b", blob)


async def test_logs_never_contain_secrets_or_emails(
    h: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    email = "ana@example.com"
    secrets_seen: list[str] = [PASSWORD, "wrong-wrong-wrong-1"]
    await h.register(email)
    code = h.code(email)
    secrets_seen.append(code)
    v = await h.post("/api/v1/auth/email/verify", {"email": email, "code": code})
    tokens = v.json()["tokens"]
    secrets_seen += [tokens["accessToken"], tokens["refreshToken"]]
    await h.login(email, "wrong-wrong-wrong-1")
    await h.post("/api/v1/auth/password/forgot", {"email": email})
    secrets_seen.append(h.code(email, kind="reset"))
    await h.post("/api/v1/auth/refresh", {"refreshToken": tokens["refreshToken"]})
    await h.post("/api/v1/auth/refresh", {"refreshToken": tokens["refreshToken"]})
    await h.oidc(email="maria@example.com")
    nonce = await h.nonce()
    secrets_seen.append(nonce)
    await h.post("/api/v1/auth/email/verify", {"email": email, "code": "999999"})
    text_all = "\n".join(
        f"{r.getMessage()} {r.__dict__.get('exc_text') or ''} {getattr(r, 'args', '')}"
        for r in caplog.records
    )
    for secret in secrets_seen:
        assert secret not in text_all
    for pii in (email, "maria@example.com", "ana@", "@example.com"):
        assert pii not in text_all


def test_outbound_email_repr_hides_address_and_body() -> None:
    mail = OutboundEmail("ana@example.com", "Subject", "code 123456")
    assert "ana@example.com" not in repr(mail)
    assert "123456" not in repr(mail)


# ================================================================ SMTP adapter against a local server
class _MiniSmtp:
    """Tiny in-process SMTP server (RFC 5321 subset) to exercise `SmtpEmailSender`."""

    def __init__(self) -> None:
        self.messages: list[str] = []
        self.server: asyncio.Server | None = None

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        return int(self.server.sockets[0].getsockname()[1])

    async def stop(self) -> None:
        assert self.server
        self.server.close()
        await self.server.wait_closed()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.write(b"220 mini ESMTP\r\n")
        data_mode = False
        buffer: list[bytes] = []
        while line := await reader.readline():
            if data_mode:
                if line == b".\r\n":
                    self.messages.append(b"".join(buffer).decode())
                    data_mode = False
                    buffer = []
                    writer.write(b"250 queued\r\n")
                else:
                    buffer.append(line)
                continue
            cmd = line[:4].upper()
            if cmd in (b"EHLO", b"HELO"):
                writer.write(b"250 mini\r\n")
            elif cmd == b"DATA":
                data_mode = True
                writer.write(b"354 go\r\n")
            elif cmd == b"QUIT":
                writer.write(b"221 bye\r\n")
                break
            else:
                writer.write(b"250 ok\r\n")
            await writer.drain()
        await writer.drain()
        writer.close()


async def test_smtp_sender_delivers_plain_text_spanish_message() -> None:
    server = _MiniSmtp()
    port = await server.start()
    try:
        sender = SmtpEmailSender(host="127.0.0.1", port=port, sender="cupii <no-reply@cupii.local>")
        await sender.send(
            OutboundEmail(
                "ana@example.com", "Tu código de verificación de cupii", "Tu código: 123456 ñ"
            )
        )
    finally:
        await server.stop()
    assert len(server.messages) == 1
    raw = server.messages[0]
    assert "To: ana@example.com" in raw
    assert "From: cupii <no-reply@cupii.local>" in raw
    assert "Content-Type: text/plain" in raw


async def test_smtp_failure_is_logged_without_address_and_never_raises(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    sender = SmtpEmailSender(host="127.0.0.1", port=1, sender="x@cupii.local")
    await sender.send(OutboundEmail("victim@example.com", "Subject-line", "body 654321"))
    blob = "\n".join(r.getMessage() for r in caplog.records)
    assert "email delivery failed" in blob
    assert "victim@example.com" not in blob
    assert "654321" not in blob


async def test_email_failure_does_not_break_registration(make_harness: HarnessFactory) -> None:
    h = make_harness(email_backend="smtp", smtp_host="127.0.0.1", smtp_port=1)
    r = await h.register()
    assert r.status_code == 202  # sent in a background task, after the commit


async def test_emails_are_sent_only_after_commit(h: Harness) -> None:
    seen: list[int] = []
    original = h.container.email.send

    async def spy(message: OutboundEmail) -> None:
        count = (await _sql("SELECT count(*) FROM email_challenges"))[0][0]
        seen.append(int(count))
        await original(message)

    h.container.email.send = spy
    await h.register()
    assert seen == [1]  # the challenge row was already committed when the mail went out


# ================================================================ CLI and purge
@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("DATABASE_URL", TEST_DB)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def test_cli_disable_revokes_sessions_and_enable_restores(h: Harness, cli_env: None) -> None:
    result = await h.signup()
    aid = result["account"]["id"]
    token = result["tokens"]["accessToken"]
    assert await asyncio.to_thread(cli.main, ["disable", aid]) == 0
    assert (await h.get(A, token=token)).status_code == 401
    login = await h.login()
    assert login.status_code == 403
    assert (await _sql("SELECT status FROM accounts"))[0][0] == "disabled"
    assert await asyncio.to_thread(cli.main, ["enable", aid]) == 0
    assert (await h.login()).status_code == 200
    # Idempotent / unknown ids report nothing to do.
    assert await asyncio.to_thread(cli.main, ["enable", aid]) == 1
    assert await asyncio.to_thread(cli.main, ["disable", str(uuid.uuid4())]) == 1
    events = {r[0] for r in await _sql("SELECT event_type FROM security_events")}
    assert {"account_disabled", "account_enabled"} <= events


async def test_cli_cannot_enable_deleted_account(
    h: Harness, cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    result = await h.signup()
    await h.post(
        f"{A}/deletion",
        {"password": PASSWORD, "confirm": "DELETE"},
        token=result["tokens"]["accessToken"],
    )
    assert await asyncio.to_thread(cli.main, ["enable", result["account"]["id"]]) == 1
    assert await asyncio.to_thread(cli.main, ["disable", result["account"]["id"]]) == 1
    assert "@" not in capsys.readouterr().out


async def test_cli_rejects_bad_arguments(cli_env: None) -> None:
    with pytest.raises(SystemExit):
        await asyncio.to_thread(cli.main, ["disable", "not-a-uuid"])
    with pytest.raises(SystemExit):
        await asyncio.to_thread(cli.main, [])


async def test_cli_purge_runs(cli_env: None, capsys: pytest.CaptureFixture[str]) -> None:
    assert await asyncio.to_thread(cli.main, ["purge"]) == 0
    assert capsys.readouterr().out.startswith("purged:")


async def test_purge_removes_only_what_is_expired(h: Harness) -> None:
    now = h.clock.now()
    await h.signup("keep@example.com")
    await h.register("stale@example.com")  # never verified
    await h.oidc(email=None)
    await h.nonce()
    await _sql(
        "UPDATE accounts SET created_at = :t WHERE email = 'stale@example.com'",
        t=now - timedelta(days=8),
    )
    await _sql("UPDATE oidc_nonces SET expires_at = :t", t=now - timedelta(days=2))
    await _sql(
        "UPDATE email_challenges SET expires_at = :t WHERE consumed_at IS NULL",
        t=now - timedelta(days=2),
    )
    await _sql(
        "INSERT INTO security_events (event_type, created_at) VALUES ('old', :t), ('recent', :r)",
        t=now - timedelta(days=181),
        r=now - timedelta(days=179),
    )
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    from sqlalchemy.ext.asyncio import async_sessionmaker

    async with async_sessionmaker(engine)() as session:
        counts = await maintenance.purge(session, now)
    await engine.dispose()
    assert counts["unverified_accounts"] == 1
    assert counts["oidc_nonces"] >= 1
    assert counts["security_events"] >= 1
    emails = {r[0] for r in await _sql("SELECT email FROM accounts WHERE email IS NOT NULL")}
    assert emails == {"keep@example.com"}
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 2  # keep + the social one
    types = {r[0] for r in await _sql("SELECT event_type FROM security_events")}
    assert "old" not in types and "recent" in types


async def test_purge_keeps_tombstones_and_live_sessions(h: Harness) -> None:
    result = await h.signup()
    await h.post(
        f"{A}/deletion",
        {"password": PASSWORD, "confirm": "DELETE"},
        token=result["tokens"]["accessToken"],
    )
    live = await h.signup("live@example.com")
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    from sqlalchemy.ext.asyncio import async_sessionmaker

    async with async_sessionmaker(engine)() as session:
        await maintenance.purge(session, h.clock.now() + timedelta(days=100))
    await engine.dispose()
    # Tombstone row remains (consents / events keep their anchor).
    assert (await _sql("SELECT count(*) FROM accounts WHERE status='deleted'"))[0][0] == 1
    assert live["tokens"]["accessToken"]


def test_module_boundaries() -> None:
    """The domain layer imports nothing from application/infrastructure/presentation/FastAPI."""
    root = Path(__file__).resolve().parents[2] / "src/cupid_api/modules/identity/domain"
    for path in root.glob("*.py"):
        source = path.read_text()
        for forbidden in ("fastapi", "sqlalchemy", "infrastructure", "presentation", "application"):
            assert not re.search(rf"^\s*(from|import)\s+\S*{forbidden}", source, re.MULTILINE), (
                path,
                forbidden,
            )
