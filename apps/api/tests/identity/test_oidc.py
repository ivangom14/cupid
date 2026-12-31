import asyncio
import base64
import hashlib
import hmac
import json
from typing import Any

from cryptography.hazmat.primitives import serialization
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cupid_api.modules.identity.application.ports import OidcVerificationError
from cupid_api.modules.identity.domain.vocabulary import AuthProvider
from cupid_api.modules.identity.infrastructure.oidc import GOOGLE_ISSUERS, JwksOidcVerifier
from tests.identity.conftest import (
    ACCEPT,
    GOOGLE_CLIENT,
    PASSWORD,
    TEST_DB,
    Harness,
    HarnessFactory,
)

A = "/api/v1/account"


async def _sql(query: str) -> list[tuple[Any, ...]]:
    engine = create_async_engine(TEST_DB, poolclass=NullPool)
    async with engine.begin() as conn:
        result = await conn.execute(text(query))
        rows = [tuple(r) for r in result.all()] if result.returns_rows else []
    await engine.dispose()
    return rows


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


# ---------------------------------------------------------------- providers / nonce
async def test_providers_reflect_configuration(h: Harness, make_harness: HarnessFactory) -> None:
    on = (await h.get("/api/v1/auth/providers")).json()
    assert {k: on[k] for k in ("emailPassword", "apple", "google", "phone")} == {
        "emailPassword": True,
        "apple": True,
        "google": True,
        "phone": True,
    }
    off = make_harness(apple_client_ids=[], google_client_ids=[], sms_provider="disabled")
    assert (await off.get("/api/v1/auth/providers")).json() == {
        "emailPassword": True,
        "apple": False,
        "google": False,
        "phone": False,
        "phoneRegions": [],
    }


async def test_disabled_provider_404(make_harness: HarnessFactory) -> None:
    h = make_harness(google_client_ids=[])
    r = await h.oidc("google")
    assert r.status_code == 404
    assert r.json()["code"] == "provider_disabled"
    assert (await h.oidc("apple", sub="a-1")).status_code == 200


async def test_unknown_provider_path_is_422(h: Harness) -> None:
    r = await h.post("/api/v1/auth/oidc/facebook", {"idToken": "x" * 20, "nonce": "n" * 20})
    assert r.status_code == 422


async def test_nonce_unique_hashed_and_expiring(h: Harness) -> None:
    a = (await h.post("/api/v1/auth/oidc/nonce")).json()
    b = (await h.post("/api/v1/auth/oidc/nonce")).json()
    assert a["nonce"] != b["nonce"]
    assert len(a["nonce"]) >= 43
    assert a["expiresAt"] == "2026-12-09T12:10:00Z"
    stored = await _sql("SELECT nonce_hash FROM oidc_nonces")
    assert all(a["nonce"].encode() not in bytes(row[0]) for row in stored)


# ---------------------------------------------------------------- sign in
async def test_google_creates_account_with_verified_email(h: Harness) -> None:
    r = await h.oidc()
    assert r.status_code == 200
    body = r.json()
    account = body["account"]
    assert account["email"] == "maria@example.com"
    assert account["emailVerified"] is True
    assert account["requirements"] == ["declare_age"]
    assert account["methods"]["password"] is False
    assert account["methods"]["identities"][0]["provider"] == "google"
    assert account["methods"]["identities"][0]["emailHint"] == "m***@example.com"
    assert body["tokens"]["refreshToken"]


async def test_apple_with_string_email_verified(h: Harness) -> None:
    r = await h.oidc("apple", sub="a-1", email="x@privaterelay.appleid.com", email_verified="true")
    assert r.status_code == 200
    assert r.json()["account"]["emailVerified"] is True


async def test_second_sign_in_same_subject_same_account_no_documents_needed(h: Harness) -> None:
    first = (await h.oidc()).json()["account"]["id"]
    again = await h.oidc(accepted=[])
    assert again.status_code == 200
    assert again.json()["account"]["id"] == first
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 1


async def test_new_account_requires_documents_and_keeps_nonce(h: Harness) -> None:
    nonce = await h.nonce()
    token = h.id_token(sub="g-9", email="z@example.com", nonce=nonce)
    body = {"idToken": token, "nonce": nonce, "acceptedDocuments": []}
    r = await h.post("/api/v1/auth/oidc/google", body)
    assert r.status_code == 422
    assert r.json()["code"] == "documents_required"
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 0
    # The same token+nonce still work once the documents are accepted (nonce not burned).
    ok = await h.post("/api/v1/auth/oidc/google", {**body, "acceptedDocuments": ACCEPT})
    assert ok.status_code == 200


async def test_unverified_provider_email_is_not_stored(h: Harness) -> None:
    r = await h.oidc(email="liar@example.com", email_verified=False)
    assert r.status_code == 200
    assert r.json()["account"]["email"] is None
    assert r.json()["account"]["requirements"] == ["declare_age"]


async def test_token_without_email(h: Harness) -> None:
    r = await h.oidc(email=None)
    assert r.status_code == 200
    assert r.json()["account"]["email"] is None


async def test_same_subject_across_providers_is_distinct(h: Harness) -> None:
    a = (await h.oidc("google", sub="same", email="a@example.com")).json()["account"]["id"]
    b = (await h.oidc("apple", sub="same", email="b@example.com")).json()["account"]["id"]
    assert a != b


# ---------------------------------------------------------------- nonce rules
async def test_nonce_cannot_be_reused(h: Harness) -> None:
    nonce = await h.nonce()
    assert (await h.oidc(nonce=nonce)).status_code == 200
    replay = await h.oidc(nonce=nonce)
    assert replay.status_code == 401
    assert replay.json()["code"] == "invalid_provider_token"


async def test_concurrent_use_of_one_nonce_succeeds_once(make_harness: HarnessFactory) -> None:
    h = make_harness(rate_limit_enabled=False)
    nonce = await h.nonce()
    token = h.id_token(sub="g-race", email="race@example.com", nonce=nonce)
    body = {"idToken": token, "nonce": nonce, "acceptedDocuments": ACCEPT}
    results = await asyncio.gather(*[h.post("/api/v1/auth/oidc/google", body) for _ in range(5)])
    codes = sorted(r.status_code for r in results)
    assert codes.count(200) == 1
    assert all(c in (200, 401, 409) for c in codes)
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 1


async def test_nonce_expires_after_ten_minutes(h: Harness) -> None:
    nonce = await h.nonce()
    h.clock.advance(minutes=10, seconds=1)
    r = await h.oidc(nonce=nonce)
    assert r.status_code == 401


async def test_nonce_mismatch_missing_and_unknown(h: Harness) -> None:
    n1, n2 = await h.nonce(), await h.nonce()
    mismatch = await h.oidc(nonce=n1, token_nonce=n2)
    assert mismatch.status_code == 401
    token = h.id_token(sub="g-1", email="a@example.com", nonce=None)
    missing = await h.post(
        "/api/v1/auth/oidc/google",
        {"idToken": token, "nonce": n1, "acceptedDocuments": ACCEPT},
    )
    assert missing.status_code == 401
    forged = "x" * 43  # never issued by this server
    unknown = await h.oidc(nonce=forged)
    assert unknown.status_code == 401
    # None of the failures burned the legitimate nonce.
    assert (await h.oidc(nonce=n1)).status_code == 200


async def test_sha256_hex_nonce_in_token_is_accepted(h: Harness) -> None:
    nonce = await h.nonce()
    hashed = hashlib.sha256(nonce.encode()).hexdigest()
    r = await h.oidc(nonce=nonce, token_nonce=hashed)
    assert r.status_code == 200


# ---------------------------------------------------------------- token validation
async def test_bad_signature_wrong_aud_iss_expired_future_iat(h: Harness) -> None:
    cases: list[dict[str, Any]] = [
        {"key": h.jwks.other},  # signed by another key
        {"aud": "someone-else"},
        {"iss": "https://evil.example.com"},
        {"exp_in": -3600},  # expired
        {"exp_in": -30},  # inside leeway: still acceptable? (60 s) -> accepted below
        {"iat_offset": 3600},  # issued in the future
    ]
    for kwargs in cases[:4]:
        r = await h.oidc(sub=f"g-{len(str(kwargs))}", **kwargs)
        assert r.status_code == 401, kwargs
        assert r.json()["code"] == "invalid_provider_token"
    assert (await h.oidc(sub="g-future", iat_offset=3600)).status_code == 401
    assert (await h.oidc(sub="g-leeway", exp_in=-30)).status_code == 200
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 1


async def test_audience_list_checks_every_configured_client(make_harness: HarnessFactory) -> None:
    h = make_harness(google_client_ids=["first-client", "second-client"])
    assert (await h.oidc(sub="g-1", aud="second-client")).status_code == 200
    assert (await h.oidc(sub="g-2", aud="third-client")).status_code == 401


async def test_alg_none_and_hs256_confusion_rejected(h: Harness) -> None:
    nonce = await h.nonce()
    claims = {
        "sub": "evil",
        "aud": GOOGLE_CLIENT,
        "iss": GOOGLE_ISSUERS[1],
        "iat": int(h.clock.now().timestamp()),
        "exp": int(h.clock.now().timestamp()) + 600,
        "nonce": nonce,
        "email": "evil@example.com",
        "email_verified": True,
    }
    payload = _b64(json.dumps(claims).encode())
    none_token = f"{_b64(json.dumps({'alg': 'none', 'typ': 'JWT'}).encode())}.{payload}."
    public_pem = h.jwks.private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    sig = _b64(hmac.new(public_pem, f"{head}.{payload}".encode(), hashlib.sha256).digest())
    for token in (none_token, f"{head}.{payload}.{sig}", "not.a.jwt.atall", "x" * 40):
        r = await h.post(
            "/api/v1/auth/oidc/google",
            {"idToken": token, "nonce": nonce, "acceptedDocuments": ACCEPT},
        )
        assert r.status_code == 401, token[:20]
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 0


async def test_verifier_with_unreachable_jwks_fails_closed(h: Harness) -> None:
    class Broken:
        def get_signing_key_from_jwt(self, token: str) -> Any:
            raise ConnectionError("jwks unreachable")

    h.container.oidc[AuthProvider.GOOGLE] = JwksOidcVerifier(
        issuers=GOOGLE_ISSUERS, clock=h.clock, key_resolver=Broken()
    )
    r = await h.oidc()
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_provider_token"
    assert "unreachable" not in r.text


async def test_verifier_requires_audiences(h: Harness) -> None:
    verifier = JwksOidcVerifier(issuers=GOOGLE_ISSUERS, clock=h.clock, key_resolver=h.jwks)
    token = h.id_token(sub="s", nonce="n", email=None)
    try:
        await verifier.verify(token, [])
    except OidcVerificationError:
        return
    raise AssertionError("empty audience must fail")


# ---------------------------------------------------------------- never link by email
async def test_existing_verified_email_requires_explicit_link(h: Harness) -> None:
    await h.signup("maria@example.com")
    r = await h.oidc(email="maria@example.com")
    assert r.status_code == 409
    assert r.json()["code"] == "link_required"
    assert (await _sql("SELECT count(*) FROM auth_identities"))[0][0] == 0
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 1
    # And the password account is untouched.
    assert (await h.login("maria@example.com", PASSWORD)).status_code == 200


async def test_social_account_email_also_requires_link_from_other_provider(h: Harness) -> None:
    await h.oidc("google", sub="g-1", email="maria@example.com")
    r = await h.oidc("apple", sub="a-1", email="maria@example.com")
    assert r.status_code == 409
    assert r.json()["code"] == "link_required"


async def test_unverified_password_account_does_not_block_or_get_linked(h: Harness) -> None:
    await h.register("maria@example.com", "attacker-chosen-pass-55")
    r = await h.oidc(email="maria@example.com")
    assert r.status_code == 200
    # The attacker's pre-registration is gone: its password no longer works.
    assert (await h.login("maria@example.com", "attacker-chosen-pass-55")).status_code == 401
    assert (await _sql("SELECT count(*) FROM accounts"))[0][0] == 1


async def test_explicit_link_unlink_flow(h: Harness) -> None:
    t = (await h.signup("maria@example.com"))["tokens"]
    assert (await h.oidc(email="maria@example.com")).status_code == 409
    nonce = await h.nonce()
    token = h.id_token(sub="g-77", email="maria@example.com", nonce=nonce)
    body = {"idToken": token, "nonce": nonce}
    linked = await h.post(f"{A}/identities/google", body, token=t["accessToken"])
    assert linked.status_code == 200
    ids = linked.json()["methods"]["identities"]
    assert [i["provider"] for i in ids] == ["google"]
    # Now the social sign-in lands on the same account.
    login = await h.oidc(sub="g-77", email="maria@example.com")
    assert login.status_code == 200
    assert login.json()["account"]["id"] == linked.json()["id"]
    # Unlink: allowed because a password remains.
    unlinked = await h.delete(f"{A}/identities/google", token=t["accessToken"])
    assert unlinked.status_code == 200
    assert unlinked.json()["methods"]["identities"] == []
    assert (await h.delete(f"{A}/identities/google", token=t["accessToken"])).status_code == 404


async def test_link_requires_auth_fresh_nonce_and_enabled_provider(
    h: Harness, make_harness: HarnessFactory
) -> None:
    nonce = await h.nonce()
    token = h.id_token(sub="g-1", email="a@example.com", nonce=nonce)
    body = {"idToken": token, "nonce": nonce}
    assert (await h.post(f"{A}/identities/google", body)).status_code == 401
    t = (await h.signup())["tokens"]
    assert (await h.post(f"{A}/identities/google", body, token=t["accessToken"])).status_code == 200
    replay = await h.post(f"{A}/identities/google", body, token=t["accessToken"])
    # Same subject on the same account: idempotent only while the nonce is valid.
    assert replay.status_code in (200, 401)
    off = make_harness(google_client_ids=[])
    t2 = (await off.signup("other@example.com"))["tokens"]
    r = await off.post(f"{A}/identities/google", body, token=t2["accessToken"])
    assert r.status_code == 404
    assert r.json()["code"] == "provider_disabled"


async def test_link_identity_in_use_by_another_account(h: Harness) -> None:
    other = (await h.oidc(sub="g-shared", email="other@example.com")).json()
    assert other["account"]["id"]
    me = (await h.signup("me@example.com"))["tokens"]
    nonce = await h.nonce()
    token = h.id_token(sub="g-shared", email="other@example.com", nonce=nonce)
    r = await h.post(
        f"{A}/identities/google", {"idToken": token, "nonce": nonce}, token=me["accessToken"]
    )
    assert r.status_code == 409
    assert r.json()["code"] == "identity_in_use"


async def test_link_second_subject_of_same_provider_conflicts(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    for sub, expected in (("g-1", 200), ("g-2", 409)):
        nonce = await h.nonce()
        token = h.id_token(sub=sub, email=None, nonce=nonce)
        r = await h.post(
            f"{A}/identities/google", {"idToken": token, "nonce": nonce}, token=t["accessToken"]
        )
        assert r.status_code == expected
        if expected == 409:
            assert r.json()["code"] == "identity_in_use"


async def test_cannot_unlink_last_sign_in_method(h: Harness) -> None:
    t = (await h.oidc()).json()["tokens"]
    r = await h.delete(f"{A}/identities/google", token=t["accessToken"])
    assert r.status_code == 409
    assert r.json()["code"] == "last_sign_in_method"
    # With a password added through the reset flow, unlinking becomes possible.
    await h.post("/api/v1/auth/password/forgot", {"email": "maria@example.com"})
    code = h.code("maria@example.com", kind="reset")
    await h.post(
        "/api/v1/auth/password/reset",
        {"email": "maria@example.com", "code": code, "newPassword": PASSWORD},
    )
    fresh = (await h.login("maria@example.com", PASSWORD)).json()["tokens"]["accessToken"]
    assert (await h.delete(f"{A}/identities/google", token=fresh)).status_code == 200


async def test_oidc_disabled_account_403(h: Harness) -> None:
    await h.oidc()
    await _sql("UPDATE accounts SET status='disabled', disabled_at=now()")
    r = await h.oidc()
    assert r.status_code == 403
    assert r.json()["code"] == "account_disabled"


async def test_oidc_deleted_identity_cannot_sign_in_as_old_account(h: Harness) -> None:
    first = (await h.oidc()).json()
    t = first["tokens"]["accessToken"]
    r = await h.post(f"{A}/deletion", {"confirm": "DELETE"}, token=t)
    assert r.status_code == 202
    again = await h.oidc(sub="g-123")
    assert again.status_code == 200
    assert again.json()["account"]["id"] != first["account"]["id"]
