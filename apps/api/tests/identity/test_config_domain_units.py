import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from pydantic import SecretStr, ValidationError

from cupid_api.core.config import DEV_AUTH_TOKEN_SECRET, Settings
from cupid_api.modules.identity.application.crypto import SecretCodec
from cupid_api.modules.identity.domain import documents
from cupid_api.modules.identity.domain.email import mask_email, normalize_email, parse_email
from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.passwords import validate_password
from cupid_api.modules.identity.domain.requirements import compute_requirements
from cupid_api.modules.identity.domain.vocabulary import AgeStatus, ClientType, ConsentKind
from cupid_api.modules.identity.infrastructure.breached import HibpRangeChecker
from cupid_api.modules.identity.infrastructure.hasher import Argon2PasswordHasher
from cupid_api.modules.identity.infrastructure.tokens import JwtTokenIssuer
from cupid_api.modules.identity.presentation.cookies import device_label
from tests.settings_helpers import DEV_TEST_SECRET

PROD_DB = SecretStr("postgresql+psycopg://cupid:S0me-Strong-Secret@db.internal:5432/cupid")
GOOD = SecretStr("prod-secret-for-tests-0123456789-abcdefghijklmnop")
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
# Phase 14: staging/production require a sender on a real, verified domain.
SENDER = "cupii <no-reply@mail.cupii.app>"


def prod(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "app_env": "production",
        "database_url": PROD_DB,
        "auth_token_secret": GOOD,
        "email_from": SENDER,
    }
    values.update(overrides)
    return Settings(**values)


# ================================================================ settings
@pytest.mark.parametrize("env", ["staging", "production"])
def test_deployed_envs_require_an_explicit_strong_secret(env: str) -> None:
    kwargs: dict[str, Any] = {"database_url": PROD_DB, "email_from": SENDER}
    with pytest.raises(ValidationError, match="AUTH_TOKEN_SECRET"):
        Settings(app_env=env, **kwargs)  # default (dev) secret
    with pytest.raises(ValidationError, match="AUTH_TOKEN_SECRET"):
        Settings(app_env=env, auth_token_secret=SecretStr(DEV_AUTH_TOKEN_SECRET), **kwargs)
    with pytest.raises(ValidationError, match="32 bytes"):
        Settings(app_env=env, auth_token_secret=SecretStr("short-secret"), **kwargs)
    assert Settings(app_env=env, auth_token_secret=GOOD, **kwargs).app_env == env


def test_dev_secret_is_acceptable_only_locally() -> None:
    assert len(DEV_AUTH_TOKEN_SECRET.encode()) >= 32
    assert Settings(app_env="test").auth_token_secret.get_secret_value() == DEV_AUTH_TOKEN_SECRET


def test_secret_from_environment_counts_as_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("AUTH_TOKEN_SECRET", GOOD.get_secret_value())
    monkeypatch.setenv("EMAIL_BACKEND", "smtp")
    monkeypatch.setenv("EMAIL_FROM", SENDER)
    assert Settings(_env_file=None).app_env == "staging"


@pytest.mark.parametrize(
    ("env", "backend", "ok"),
    [
        ("development", "console", True),
        ("development", "memory", True),
        ("development", "smtp", True),
        ("test", "memory", True),
        ("test", "console", False),
        ("staging", "smtp", True),
        ("staging", "memory", False),
        ("staging", "console", False),
        ("production", "smtp", True),
        ("production", "memory", False),
        ("production", "console", False),
    ],
)
def test_email_backend_rules(env: str, backend: str, ok: bool) -> None:
    kwargs: dict[str, Any] = (
        {"database_url": PROD_DB, "auth_token_secret": GOOD, "email_from": SENDER}
        if env in ("staging", "production")
        else {"auth_token_secret": DEV_TEST_SECRET}
        if env == "development"
        else {}
    )
    if ok:
        assert Settings(app_env=env, email_backend=backend, **kwargs).email_backend == backend
    else:
        with pytest.raises(ValidationError, match="email_backend"):
            Settings(app_env=env, email_backend=backend, **kwargs)


def test_invalid_email_backend_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(email_backend="sendgrid")


def test_cookie_secure_false_only_with_explicit_local_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    with pytest.raises(ValidationError, match="app_env"):  # B-03: APP_ENV is mandatory
        Settings(_env_file=None, auth_cookie_secure=False)  # APP_ENV left implicit
    assert (
        Settings(
            app_env="development", auth_token_secret=DEV_TEST_SECRET, auth_cookie_secure=False
        ).auth_cookie_secure
        is False
    )
    assert Settings(app_env="test", auth_cookie_secure=False).auth_cookie_secure is False
    with pytest.raises(ValidationError, match="auth_cookie_secure"):
        prod(auth_cookie_secure=False)
    with pytest.raises(ValidationError, match="auth_cookie_secure"):
        Settings(
            app_env="staging",
            database_url=PROD_DB,
            auth_token_secret=GOOD,
            auth_cookie_secure=False,
        )
    assert Settings(app_env="test", _env_file=None).auth_cookie_secure is True


@pytest.mark.parametrize(
    "sender",
    [
        "cupii <no-reply@cupii.local>",
        "no-reply@localhost",
        "cupii <no-reply@example.com>",
    ],
)
def test_deployed_envs_require_a_real_sender_domain(sender: str) -> None:
    with pytest.raises(ValidationError, match="EMAIL_FROM"):
        prod(email_from=sender)
    assert prod().email_from == SENDER


def test_deployed_envs_require_strong_argon2() -> None:
    with pytest.raises(ValidationError, match="Argon2id"):
        prod(password_hash_memory_cost_kib=8)
    with pytest.raises(ValidationError, match="Argon2id"):
        prod(password_hash_time_cost=1)
    assert prod().password_hash_memory_cost_kib == 65536


def test_identity_defaults() -> None:
    s = Settings(app_env="development", auth_token_secret=DEV_TEST_SECRET)
    assert (s.access_token_ttl_seconds, s.refresh_idle_days, s.refresh_absolute_days) == (
        600,
        30,
        90,
    )
    assert s.refresh_grace_seconds == 15
    assert s.code_max_attempts == 5
    assert s.trusted_proxy_hops == 0
    assert s.rate_limit_enabled is True
    assert s.apple_client_ids == [] and s.google_client_ids == []
    assert s.breached_password_check_enabled is False
    assert (
        s.password_hash_time_cost,
        s.password_hash_memory_cost_kib,
        s.password_hash_parallelism,
    ) == (3, 65536, 4)


def test_secrets_never_in_repr() -> None:
    s = prod(smtp_password=SecretStr("smtp-pass-123"), smtp_starttls=True)
    text = repr(s) + str(s)
    assert GOOD.get_secret_value() not in text
    assert "smtp-pass-123" not in text


# ================================================================ email / password domain
def test_normalize_email() -> None:
    assert normalize_email("  Ana@Example.COM ") == "ana@example.com"
    assert normalize_email("a.na+x@example.com") == "a.na+x@example.com"
    assert normalize_email("josé@example.com") == normalize_email("josé@example.com")


@pytest.mark.parametrize(
    "bad", ["", " ", "a", "a@", "@b.com", "a@b", "a b@c.com", "a@b..com", '"q"@example.com']
)
def test_parse_email_rejects(bad: str) -> None:
    with pytest.raises(AuthError) as exc:
        parse_email(bad)
    assert exc.value.code == "email_invalid"


def test_mask_email() -> None:
    assert mask_email("alice@example.com") == "a***@example.com"
    assert "lice" not in mask_email("alice@example.com")


def test_password_boundaries() -> None:
    validate_password("x7Kq-9zPv2", None)  # exactly 10
    with pytest.raises(AuthError):
        validate_password("x7Kq-9zPv", None)
    long_ok = "aB3" * 42 + "q7"  # 128
    validate_password(long_ok, None)
    with pytest.raises(AuthError) as exc:
        validate_password(long_ok + "z", None)
    assert exc.value.code == "password_too_long"


@pytest.mark.parametrize("pw", ["Letmein123", "ILOVEYOU!!", "contraseña1234", "Welcome2024!!"])
def test_common_passwords_variants(pw: str) -> None:
    with pytest.raises(AuthError) as exc:
        validate_password(pw, None)
    assert exc.value.code == "password_too_common"


def test_reasonable_passphrases_are_not_flagged() -> None:
    for pw in ("tangerine-orbit-quietly-9", "mi gato come atún los lunes", "Zx9#vQ2!pL7@"):
        validate_password(pw, "someone@example.com")


# ================================================================ requirements / documents
def test_requirements_order_and_conditions() -> None:
    full = {ConsentKind.TERMS_OF_USE, ConsentKind.PRIVACY_NOTICE, ConsentKind.ADULT_DECLARATION}
    base: dict[str, Any] = {
        "has_email": True,
        "email_verified": True,
        "age_status": AgeStatus.DECLARED,
    }
    assert compute_requirements(**base, current_accepted=full) == []
    assert [
        r.value
        for r in compute_requirements(
            has_email=True,
            email_verified=False,
            age_status=AgeStatus.UNDECLARED,
            current_accepted=set(),
        )
    ] == ["verify_email", "accept_documents", "declare_age"]
    assert (
        compute_requirements(
            **{**base, "has_email": False, "email_verified": False}, current_accepted=full
        )
        == []
    )
    # Declared age but adult declaration outdated -> must accept again.
    assert [
        r.value
        for r in compute_requirements(
            **base, current_accepted={ConsentKind.TERMS_OF_USE, ConsentKind.PRIVACY_NOTICE}
        )
    ] == ["accept_documents"]
    # Undeclared age does not demand the adult document by itself.
    assert [
        r.value
        for r in compute_requirements(
            has_email=True,
            email_verified=True,
            age_status=AgeStatus.UNDECLARED,
            current_accepted={ConsentKind.TERMS_OF_USE, ConsentKind.PRIVACY_NOTICE},
        )
    ] == ["declare_age"]


def test_documents_catalog_rules() -> None:
    assert documents.DOCUMENT_VERSION == "2026-12-dev"
    assert all(d.provisional for d in documents.DOCUMENTS)
    required = {d.kind for d in documents.DOCUMENTS if d.required}
    assert required == {
        ConsentKind.TERMS_OF_USE,
        ConsentKind.PRIVACY_NOTICE,
        ConsentKind.ADULT_DECLARATION,
    }
    accepted = documents.check_signup_acceptance(
        [
            (ConsentKind.TERMS_OF_USE, "2026-12-dev"),
            (ConsentKind.PRIVACY_NOTICE, "2026-12-dev"),
            (ConsentKind.ADULT_DECLARATION, "2026-12-dev"),
            (ConsentKind.TERMS_OF_USE, "2026-12-dev"),
        ]
    )
    assert set(accepted) == {ConsentKind.TERMS_OF_USE, ConsentKind.PRIVACY_NOTICE}


# ================================================================ crypto / hasher / tokens
def test_codec_digests_are_keyed_and_bound() -> None:
    a, b = SecretCodec(b"k" * 32), SecretCodec(b"j" * 32)
    acc = uuid.uuid4()
    d = a.code_digest("verify_email", acc, "123456")
    assert len(d) == 32
    assert d != b.code_digest("verify_email", acc, "123456")  # key bound
    assert d != a.code_digest("reset_password", acc, "123456")  # purpose bound
    assert d != a.code_digest("verify_email", uuid.uuid4(), "123456")  # account bound
    assert d != hashlib.sha256(b"123456").digest()
    assert a.rate_key("x@y.com") != "x@y.com"
    assert a.token_hash("t") == hashlib.sha256(b"t").digest()


def test_code_and_token_generation() -> None:
    codes = {SecretCodec.new_code() for _ in range(200)}
    assert all(len(c) == 6 and c.isdigit() for c in codes)
    assert len(codes) > 150
    tokens = {SecretCodec.new_refresh_token() for _ in range(100)}
    assert len(tokens) == 100
    assert all(len(t) >= 43 for t in tokens)  # 256 bits base64url


async def test_hasher_roundtrip_and_rehash() -> None:
    weak = Argon2PasswordHasher(time_cost=1, memory_cost_kib=8, parallelism=1)
    strong = Argon2PasswordHasher(time_cost=2, memory_cost_kib=16, parallelism=1)
    h = await weak.hash("pw-correct-horse")
    assert h.startswith("$argon2id$")
    assert await weak.verify(h, "pw-correct-horse")
    assert not await weak.verify(h, "pw-wrong")
    assert not await weak.verify("not-a-hash", "x")
    assert not weak.needs_rehash(h)
    assert strong.needs_rehash(h)
    assert strong.needs_rehash("garbage")
    assert await weak.hash("same") != await weak.hash("same")  # random salt


def test_token_issuer_unit() -> None:
    issuer = JwtTokenIssuer(secret=b"s" * 40, issuer="cupii", audience="cupii-app", ttl_seconds=600)
    acc, sid = uuid.uuid4(), uuid.uuid4()
    token, exp = issuer.issue(acc, sid, NOW)
    assert exp == NOW + timedelta(seconds=600)
    claims = issuer.verify(token, NOW + timedelta(minutes=5))
    assert (claims.account_id, claims.session_id) == (acc, sid)
    with pytest.raises(AuthError) as expired:
        issuer.verify(token, NOW + timedelta(minutes=10))
    assert expired.value.code == "token_expired"
    other = JwtTokenIssuer(secret=b"z" * 40, issuer="cupii", audience="cupii-app", ttl_seconds=600)
    with pytest.raises(AuthError) as bad:
        other.verify(token, NOW)
    assert bad.value.code == "not_authenticated"
    header = jwt.get_unverified_header(token)
    assert header["alg"] == "HS256"


# ================================================================ misc adapters
def test_device_label_is_coarse() -> None:
    ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15"
    assert device_label(ua, ClientType.NATIVE) == "iPhone"
    assert device_label(ua, ClientType.WEB) == "Navegador en iPhone"
    assert device_label(None, ClientType.WEB) == "Navegador web"
    assert device_label(None, ClientType.NATIVE) == "App móvil"
    assert "605" not in (device_label(ua, ClientType.WEB) or "")


async def test_hibp_adapter_is_k_anonymous_and_fails_open(monkeypatch: pytest.MonkeyPatch) -> None:
    checker = HibpRangeChecker()
    seen: list[str] = []
    digest = hashlib.sha1(b"hunter2-hunter2", usedforsecurity=False).hexdigest().upper()

    def fake_fetch(prefix: str) -> str:
        seen.append(prefix)
        return f"{digest[5:]}:42\r\nAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA:1"

    monkeypatch.setattr(checker, "_fetch", fake_fetch)
    assert await checker.is_breached("hunter2-hunter2") is True
    assert seen == [digest[:5]]  # only the 5-char prefix leaves the process
    assert await checker.is_breached("another-clean-pass-77") is False

    def boom(prefix: str) -> str:
        raise TimeoutError

    monkeypatch.setattr(checker, "_fetch", boom)
    assert await checker.is_breached("hunter2-hunter2") is False
