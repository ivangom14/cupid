"""Identity test harness: real PostgreSQL (`cupid_test`), memory mail, fake clock, local JWKS."""

import asyncio
import re
import time
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import jwt
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.core.config import Settings
from cupid_api.main import create_app
from cupid_api.modules.identity.application.ports import OutboundEmail, OutboundSms
from cupid_api.modules.identity.domain.vocabulary import AuthProvider
from cupid_api.modules.identity.infrastructure.email_senders import (
    MemoryEmailSender,
    SuppressingEmailSender,
)
from cupid_api.modules.identity.infrastructure.oidc import (
    APPLE_ISSUERS,
    GOOGLE_ISSUERS,
    JwksOidcVerifier,
)
from cupid_api.modules.identity.infrastructure.sms_senders import MemorySmsSender

API_ROOT = Path(__file__).resolve().parents[2]
TEST_DB = Settings().test_database_url.get_secret_value()
TABLES = (
    "security_events, consent_records, oidc_nonces, email_challenges, auth_refresh_tokens, "
    "auth_sessions, auth_identities, password_credentials, phone_challenges, accounts, "
    "safety_events, moderation_audit_log"
)
PASSWORD = "horse-staple-lantern-42"
OTHER_PASSWORD = "violet-anchor-meadow-77"
START = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
ORIGIN = "http://localhost:8081"
WEB = {"X-Cupii-Client": "web", "Origin": ORIGIN}
ACCEPT = [
    {"kind": "terms_of_use", "version": "2026-12-dev"},
    {"kind": "privacy_notice", "version": "2026-12-dev"},
]
GOOGLE_CLIENT = "google-test-client"
# Phase 14B: reserved fictional Spanish mobile ranges are not guaranteed, so tests use numbers
# that only ever reach the in-memory SMS adapter (no real message is ever sent).
PHONE_NATIONAL = "612 345 678"
PHONE_E164 = "+34612345678"
OTHER_PHONE_NATIONAL = "623 456 789"
OTHER_PHONE_E164 = "+34623456789"
APPLE_CLIENT = "com.cupii.test"


class FakeClock:
    def __init__(self, start: datetime = START) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now

    def advance(self, **kwargs: float) -> None:
        self._now += timedelta(**kwargs)


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = TEST_DB
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
async def clean_tables(migrated_database: None) -> None:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    await engine.dispose()


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "app_env": "test",
        "database_url": SecretStr(TEST_DB),
        "email_backend": "memory",
        "auth_cookie_secure": False,
        "password_hash_time_cost": 1,
        "password_hash_memory_cost_kib": 8,
        "password_hash_parallelism": 1,
        "cors_origins": [ORIGIN],
        "apple_client_ids": [APPLE_CLIENT],
        "google_client_ids": [GOOGLE_CLIENT],
    }
    # The in-memory SMS adapter only exists in `test` (the settings refuse it elsewhere).
    if overrides.get("app_env", "test") == "test":
        values["sms_provider"] = "memory"
    values.update(overrides)
    return Settings(**values)


class LocalKey:
    def __init__(self, key: Any) -> None:
        self.key = key


class LocalJwks:
    """Test double for PyJWKClient: resolves the public key locally (no network)."""

    def __init__(self) -> None:
        self.private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.other = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def get_signing_key_from_jwt(self, token: str) -> LocalKey:
        return LocalKey(self.private.public_key())

    def token(
        self,
        *,
        sub: str,
        aud: str,
        iss: str,
        nonce: str | None,
        now: datetime,
        email: str | None = None,
        email_verified: bool | str = True,
        exp_in: int = 600,
        iat_offset: int = 0,
        key: Any = None,
        alg: str = "RS256",
        extra: dict[str, Any] | None = None,
    ) -> str:
        claims: dict[str, Any] = {
            "sub": sub,
            "aud": aud,
            "iss": iss,
            "iat": int(now.timestamp()) + iat_offset,
            "exp": int(now.timestamp()) + exp_in,
        }
        if nonce is not None:
            claims["nonce"] = nonce
        if email is not None:
            claims["email"] = email
            claims["email_verified"] = email_verified
        claims.update(extra or {})
        return jwt.encode(claims, key or self.private, algorithm=alg)


class Harness:
    def __init__(self, app: Any, client: httpx.AsyncClient, clock: FakeClock) -> None:
        self.app = app
        self.client = client
        self.clock = clock
        self.jwks = LocalJwks()
        self.container = app.state.identity
        self.container.clock = clock
        self.container.oidc[AuthProvider.GOOGLE] = JwksOidcVerifier(
            issuers=GOOGLE_ISSUERS, clock=clock, key_resolver=self.jwks
        )
        self.container.oidc[AuthProvider.APPLE] = JwksOidcVerifier(
            issuers=APPLE_ISSUERS, clock=clock, key_resolver=self.jwks
        )

    # ---- mail
    @property
    def mail(self) -> list[OutboundEmail]:
        sender = self.container.email
        if isinstance(sender, SuppressingEmailSender):
            sender = sender.inner
        assert isinstance(sender, MemoryEmailSender)
        return sender.outbox

    def mails_to(self, email: str) -> list[OutboundEmail]:
        return [m for m in self.mail if m.to == email]

    def code(self, email: str, *, kind: str = "verification") -> str:
        needle = "verificación" if kind == "verification" else "contraseña"
        for message in reversed(self.mails_to(email)):
            match = re.search(r"\b(\d{6})\b", message.body)
            if match and needle in message.subject.lower():
                return match.group(1)
        msg = f"no {kind} code for {email}"
        raise AssertionError(msg)

    # ---- sms (Phase 14B): memory adapter, nothing leaves the process
    @property
    def sms(self) -> list[OutboundSms]:
        sender = self.container.sms
        assert isinstance(sender, MemorySmsSender)
        return sender.outbox

    def sms_code(self, phone: str = PHONE_E164) -> str:
        for message in reversed(self.sms):
            if message.to == phone:
                match = re.search(r"\b(\d{6})\b", message.body)
                assert match
                return match.group(1)
        msg = f"no sms code for {phone[:4]}"
        raise AssertionError(msg)

    async def phone_code(
        self, phone: str = PHONE_NATIONAL, region: str | None = "ES", **kwargs: Any
    ) -> httpx.Response:
        body: dict[str, Any] = {"phone": phone}
        if region is not None:
            body["region"] = region
        return await self.post("/api/v1/auth/phone/code", body, **kwargs)

    async def phone_verify(
        self,
        code: str,
        phone: str = PHONE_NATIONAL,
        region: str | None = "ES",
        accepted: list[dict[str, str]] | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        body: dict[str, Any] = {
            "phone": phone,
            "code": code,
            "acceptedDocuments": ACCEPT if accepted is None else accepted,
        }
        if region is not None:
            body["region"] = region
        return await self.post("/api/v1/auth/phone/verify", body, **kwargs)

    async def phone_signup(self, phone: str = PHONE_NATIONAL) -> dict[str, Any]:
        r = await self.phone_code(phone)
        assert r.status_code == 202, r.text
        e164 = phone if phone.startswith("+") else "+34" + phone.replace(" ", "")
        v = await self.phone_verify(self.sms_code(e164), phone)
        assert v.status_code == 200, v.text
        result: dict[str, Any] = v.json()
        return result

    # ---- http
    async def post(
        self, path: str, json: Any = None, *, token: str | None = None, **kwargs: Any
    ) -> httpx.Response:
        if (
            path.endswith("/auth/email/verify")
            and isinstance(json, dict)
            and "password" not in json
        ):
            json = {**json, "password": PASSWORD}  # verification also proves the password
        return await self.client.post(path, json=json, headers=self._h(token, kwargs), **kwargs)

    async def get(self, path: str, *, token: str | None = None, **kwargs: Any) -> httpx.Response:
        return await self.client.get(path, headers=self._h(token, kwargs), **kwargs)

    async def put(
        self, path: str, json: Any = None, *, token: str | None = None, **kwargs: Any
    ) -> httpx.Response:
        return await self.client.put(path, json=json, headers=self._h(token, kwargs), **kwargs)

    async def delete(self, path: str, *, token: str | None = None, **kwargs: Any) -> httpx.Response:
        return await self.client.delete(path, headers=self._h(token, kwargs), **kwargs)

    @staticmethod
    def _h(token: str | None, kwargs: dict[str, Any]) -> dict[str, str]:
        headers: dict[str, str] = dict(kwargs.pop("headers", None) or {})
        cookies: dict[str, str] | None = kwargs.pop("cookies", None)
        if cookies:  # explicit Cookie header (per-request cookies are deprecated in httpx)
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    # ---- flows
    async def register(
        self, email: str = "ana@example.com", password: str = PASSWORD, **kwargs: Any
    ) -> httpx.Response:
        return await self.post(
            "/api/v1/auth/register",
            {"email": email, "password": password, "acceptedDocuments": ACCEPT},
            **kwargs,
        )

    async def signup(
        self,
        email: str = "ana@example.com",
        password: str = PASSWORD,
        *,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Register + verify the code; returns the AuthResult JSON."""
        r = await self.register(email, password, headers=headers)
        assert r.status_code == 202, r.text
        v = await self.post(
            "/api/v1/auth/email/verify",
            {"email": email, "code": self.code(email), "password": password},
            headers=headers,
        )
        assert v.status_code == 200, v.text
        result: dict[str, Any] = v.json()
        return result

    async def login(
        self,
        email: str = "ana@example.com",
        password: str = PASSWORD,
        *,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        return await self.post(
            "/api/v1/auth/login", {"email": email, "password": password}, headers=headers
        )

    async def ready_user(self, email: str = "ana@example.com") -> dict[str, Any]:
        """Verified, adult, documents accepted: no pending requirements."""
        result = await self.signup(email)
        token = result["tokens"]["accessToken"]
        r = await self.put(
            "/api/v1/account/age",
            {"birthDate": "1990-05-17", "confirmsAdult": True},
            token=token,
        )
        assert r.status_code == 200, r.text
        assert r.json()["requirements"] == []
        return result

    async def nonce(self) -> str:
        r = await self.post("/api/v1/auth/oidc/nonce")
        assert r.status_code == 200
        return str(r.json()["nonce"])

    def id_token(self, provider: str = "google", **kwargs: Any) -> str:
        iss = GOOGLE_ISSUERS[1] if provider == "google" else APPLE_ISSUERS[0]
        aud = GOOGLE_CLIENT if provider == "google" else APPLE_CLIENT
        values: dict[str, Any] = {"iss": iss, "aud": aud, "now": self.clock.now()}
        values.update(kwargs)
        return self.jwks.token(**values)

    async def oidc(
        self,
        provider: str = "google",
        *,
        sub: str = "g-123",
        email: str | None = "maria@example.com",
        accepted: list[dict[str, str]] | None = None,
        nonce: str | None = None,
        token_nonce: str | None = None,
        headers: dict[str, str] | None = None,
        **token_kwargs: Any,
    ) -> httpx.Response:
        nonce = nonce or await self.nonce()
        token = self.id_token(
            provider,
            sub=sub,
            email=email,
            nonce=token_nonce if token_nonce is not None else nonce,
            **token_kwargs,
        )
        return await self.post(
            f"/api/v1/auth/oidc/{provider}",
            {
                "idToken": token,
                "nonce": nonce,
                "acceptedDocuments": ACCEPT if accepted is None else accepted,
            },
            headers=headers,
        )


HarnessFactory = Callable[..., Harness]


@pytest.fixture
async def make_harness() -> AsyncIterator[HarnessFactory]:
    created: list[tuple[Any, httpx.AsyncClient]] = []

    def factory(**overrides: Any) -> Harness:
        app = create_app(make_settings(**overrides))
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        )
        created.append((app, client))
        return Harness(app, client, FakeClock())

    yield factory
    for app, client in created:
        await client.aclose()
        await app.state.engine.dispose()
    await asyncio.sleep(0)


@pytest.fixture
def h(make_harness: HarnessFactory) -> Harness:
    return make_harness()


def now_ts() -> float:
    return time.time()
