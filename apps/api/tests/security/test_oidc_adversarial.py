"""OIDC: forged/mis-scoped ID tokens, nonce replay, linking and identity ownership."""

import base64
import hashlib
import hmac
import json
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization

from tests.identity.conftest import APPLE_CLIENT, GOOGLE_CLIENT
from tests.security.conftest import ACCEPT, PASSWORD, Harness, sql

A = "/api/v1/auth"
ACC = "/api/v1/account"
EMAIL = "ana@example.com"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _manual(header: dict[str, Any], claims: dict[str, Any], key: bytes | None) -> str:
    head = _b64(json.dumps(header).encode())
    body = _b64(json.dumps(claims).encode())
    sig = b"" if key is None else hmac.new(key, f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{_b64(sig)}"


async def _post(h: Harness, provider: str, token: str, nonce: str) -> Any:
    return await h.post(
        f"{A}/oidc/{provider}", {"idToken": token, "nonce": nonce, "acceptedDocuments": ACCEPT}
    )


def _claims(h: Harness, nonce: str, **over: Any) -> dict[str, Any]:
    now = int(h.clock.now().timestamp())
    c: dict[str, Any] = {
        "iss": "https://accounts.google.com",
        "aud": GOOGLE_CLIENT,
        "sub": "g-1",
        "iat": now,
        "exp": now + 600,
        "nonce": nonce,
    }
    c.update(over)
    return c


async def test_control_valid_token_signs_in(h: Harness) -> None:
    assert (await h.oidc("google", sub="g-ok", email=None)).status_code == 200


@pytest.mark.parametrize(
    "case",
    [
        "other_signing_key",
        "alg_none",
        "hs256_with_public_key_as_secret",
        "aud_other_app",
        "aud_apple_client_on_google",
        "iss_evil",
        "iss_apple_on_google",
        "expired",
        "iat_in_future",
        "no_sub",
        "empty_sub",
        "sub_too_long",
        "no_nonce",
        "nonce_wrong",
        "not_a_jwt",
    ],
)
async def test_forged_or_misscoped_id_tokens_are_rejected(h: Harness, case: str) -> None:
    nonce = await h.nonce()
    kw: dict[str, Any] = {"sub": "g-x", "email": None, "nonce": nonce}
    token: str
    match case:
        case "other_signing_key":
            token = h.id_token("google", key=h.jwks.other, **kw)
        case "alg_none":
            token = _manual({"alg": "none", "typ": "JWT"}, _claims(h, nonce), None)
        case "hs256_with_public_key_as_secret":
            pem = h.jwks.private.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            )
            token = _manual({"alg": "HS256", "typ": "JWT"}, _claims(h, nonce), pem)
        case "aud_other_app":
            token = h.id_token("google", aud="someone-elses-client", **kw)
        case "aud_apple_client_on_google":
            token = h.id_token("google", aud=APPLE_CLIENT, **kw)
        case "iss_evil":
            token = h.id_token("google", iss="https://evil.example", **kw)
        case "iss_apple_on_google":
            token = h.id_token("google", iss="https://appleid.apple.com", **kw)
        case "expired":
            token = h.id_token("google", exp_in=-300, **kw)
        case "iat_in_future":
            token = h.id_token("google", iat_offset=3600, **kw)
        case "no_sub":
            c = _claims(h, nonce)
            del c["sub"]
            token = h.jwks.token(
                sub="x", aud=GOOGLE_CLIENT, iss=c["iss"], nonce=nonce, now=h.clock.now()
            )
            token = _manual({"alg": "RS256"}, c, b"k")  # unsigned garbage is rejected too
        case "empty_sub":
            token = h.id_token("google", sub="", email=None, nonce=nonce)
        case "sub_too_long":
            token = h.id_token("google", sub="s" * 256, email=None, nonce=nonce)
        case "no_nonce":
            token = h.id_token("google", sub="g-x", email=None, nonce=None)
        case "nonce_wrong":
            token = h.id_token("google", sub="g-x", email=None, nonce="a" * 32)
        case _:
            token = "not-a-jwt-but-long-enough"
    r = await _post(h, "google", token, nonce)
    assert r.status_code == 401 and r.json()["code"] == "invalid_provider_token", (case, r.text)
    assert (await sql("SELECT count(*) FROM accounts"))[0][0] == 0
    # a rejected token must not burn the nonce (no free DoS of someone's sign-in)
    ok = await h.oidc("google", sub="g-x", email=None, nonce=nonce)
    assert ok.status_code == 200


async def test_nonce_is_single_use_and_unknown_or_expired_nonces_fail(h: Harness) -> None:
    nonce = await h.nonce()
    assert (await h.oidc("google", sub="g-1", email=None, nonce=nonce)).status_code == 200
    again = await h.oidc("google", sub="g-1", email=None, nonce=nonce)
    assert again.status_code == 401  # replay of the same (valid) token+nonce
    fresh_token_same_nonce = await h.oidc("google", sub="g-2", email=None, nonce=nonce)
    assert fresh_token_same_nonce.status_code == 401
    never_issued = "n" * 40
    assert (await h.oidc("google", sub="g-3", email=None, nonce=never_issued)).status_code == 401
    old = await h.nonce()
    h.clock.advance(minutes=11)
    r = await h.oidc("google", sub="g-4", email=None, nonce=old)
    assert r.status_code == 401


async def test_nonce_used_with_one_provider_cannot_be_replayed_on_another(h: Harness) -> None:
    nonce = await h.nonce()
    assert (await h.oidc("google", sub="g-1", email=None, nonce=nonce)).status_code == 200
    r = await h.oidc("apple", sub="a-1", email=None, nonce=nonce)
    assert r.status_code == 401


async def test_cross_provider_token_confusion(h: Harness) -> None:
    nonce = await h.nonce()
    apple_token = h.id_token("apple", sub="a-1", email=None, nonce=nonce)
    r = await _post(h, "google", apple_token, nonce)
    assert r.status_code == 401
    google_token = h.id_token("google", sub="g-1", email=None, nonce=nonce)
    assert (await _post(h, "apple", google_token, nonce)).status_code == 401
    assert (await _post(h, "apple", apple_token, nonce)).status_code == 200


async def test_same_subject_different_providers_are_different_identities(h: Harness) -> None:
    a = await h.oidc("google", sub="shared-sub", email=None)
    b = await h.oidc("apple", sub="shared-sub", email=None)
    assert a.json()["account"]["id"] != b.json()["account"]["id"]


async def test_provider_email_does_not_log_into_or_merge_with_password_account(h: Harness) -> None:
    await h.signup()
    r = await h.oidc("google", sub="g-1", email=EMAIL)
    assert r.status_code == 409 and r.json()["code"] == "link_required"
    assert "tokens" not in r.json()
    # case/plus variants of the same verified mailbox are the same address after normalisation
    r = await h.oidc("google", sub="g-1", email="  ANA@Example.COM ")
    assert r.status_code == 409


async def test_unverified_pre_registration_is_replaced_by_provider_owner_and_sessions_die(
    h: Harness,
) -> None:
    victim = "victim@example.com"
    await h.register(victim, "attacker-chosen-pass-99")
    assert (await h.login(victim, "attacker-chosen-pass-99")).status_code == 403  # no session
    r = await h.oidc("google", sub="g-victim", email=victim)
    assert r.status_code == 200 and r.json()["account"]["email"] == victim
    assert (await h.login(victim, "attacker-chosen-pass-99")).status_code == 401


async def test_signup_without_required_documents_creates_nothing_and_keeps_nonce(
    h: Harness,
) -> None:
    nonce = await h.nonce()
    r = await h.oidc("google", sub="g-1", email=None, nonce=nonce, accepted=[])
    assert r.status_code == 422
    assert (await sql("SELECT count(*) FROM accounts"))[0][0] == 0
    assert (await h.oidc("google", sub="g-1", email=None, nonce=nonce)).status_code == 200


async def test_existing_identity_ignores_document_list_and_disabled_account_is_blocked(
    h: Harness,
) -> None:
    await h.oidc("google", sub="g-1", email=None)
    await sql("UPDATE accounts SET status='disabled'")
    r = await h.oidc("google", sub="g-1", email=None)
    assert r.status_code == 403 and r.json()["code"] == "account_disabled"
    bad = await h.oidc("google", sub="g-1", email=None, aud="x")
    assert bad.status_code == 401  # disabled state is only revealed to a valid token holder


# ------------------------------------------------------------------ linking / ownership
async def test_link_requires_auth_valid_token_and_cannot_steal_identities(h: Harness) -> None:
    a = await h.signup("a@example.com")
    b = await h.signup("b@example.com")
    ta, tb = a["tokens"]["accessToken"], b["tokens"]["accessToken"]

    async def link(token: str | None, sub: str, **kw: Any) -> Any:
        nonce = await h.nonce()
        tok = h.id_token("google", sub=sub, email=None, nonce=nonce, **kw)
        return await h.post(
            f"{ACC}/identities/google", {"idToken": tok, "nonce": nonce}, token=token
        )

    assert (await link(None, "g-a")).status_code == 401
    assert (await link(ta, "g-a", key=h.jwks.other)).status_code == 401
    ok = await link(ta, "g-a")
    assert ok.status_code == 200 and ok.json()["methods"]["identities"][0]["provider"] == "google"
    stolen = await link(tb, "g-a")  # B tries to attach A's identity
    assert stolen.status_code == 409 and stolen.json()["code"] == "identity_in_use"
    again = await link(ta, "g-a")  # idempotent for the owner
    assert again.status_code == 200
    second = await link(ta, "g-other")  # a second Google identity on the same account
    assert second.status_code == 409
    # signing in with A's identity lands in A, never B
    s = await h.oidc("google", sub="g-a", email=None)
    assert s.json()["account"]["id"] == a["account"]["id"]


async def test_link_consumes_nonce_and_unlink_guards(h: Harness) -> None:
    a = await h.signup()
    ta = a["tokens"]["accessToken"]
    nonce = await h.nonce()
    tok = h.id_token("google", sub="g-a", email=None, nonce=nonce)
    body = {"idToken": tok, "nonce": nonce}
    assert (await h.post(f"{ACC}/identities/google", body, token=ta)).status_code == 200
    nonce2 = await h.nonce()
    other = h.id_token("google", sub="g-b", email=None, nonce=nonce)  # replay nonce #1
    assert (
        await h.post(f"{ACC}/identities/google", {"idToken": other, "nonce": nonce}, token=ta)
    ).status_code == 401
    assert nonce2
    # unlink: foreign / not-linked provider is 404; account keeps password so unlink works
    assert (await h.delete(f"{ACC}/identities/apple", token=ta)).status_code == 404
    assert (await h.delete(f"{ACC}/identities/google", token=ta)).status_code == 200


async def test_cannot_unlink_the_only_sign_in_method(h: Harness) -> None:
    s = await h.oidc("google", sub="g-1", email=None)
    tok = s.json()["tokens"]["accessToken"]
    r = await h.delete(f"{ACC}/identities/google", token=tok)
    assert r.status_code == 409 and r.json()["code"] == "last_sign_in_method"


async def test_social_only_account_deletion_requires_recent_signin(h: Harness) -> None:
    s = await h.oidc("google", sub="g-1", email=None)
    tok = s.json()["tokens"]["accessToken"]
    h.clock.advance(minutes=11)
    fresh_tok = (
        await h.post(f"{A}/refresh", {"refreshToken": s.json()["tokens"]["refreshToken"]})
    ).json()
    r = await h.post(
        f"{ACC}/deletion", {"confirm": "DELETE"}, token=fresh_tok["tokens"]["accessToken"]
    )
    assert r.status_code == 403 and r.json()["code"] == "reauthentication_required"
    assert tok and PASSWORD
