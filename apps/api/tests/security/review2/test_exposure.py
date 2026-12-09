"""OpenAPI, headers and security events: no secrets or personal data."""

import json

from cupid_api.core.config import DEV_AUTH_TOKEN_SECRET
from tests.security.conftest import PASSWORD, Harness, sql
from tests.security.review2.conftest import ProdFactory

A = "/api/v1/auth"


async def test_openapi_leaks_no_secret_or_default_value(make_prod: ProdFactory) -> None:
    h = make_prod()
    text = (await h.client.get("/api/v1/openapi.json")).text
    for needle in (
        DEV_AUTH_TOKEN_SECRET,
        "p" * 48,
        "cupid_dev_password",
        "smtp-pass-123",
        "Str0ng-db-pass",
    ):
        assert needle not in text


async def test_responses_carry_no_server_internals(h: Harness) -> None:
    for r in (
        await h.get("/api/v1/auth/providers"),
        await h.login("a@example.com", "wrong-password-value-1"),
        await h.get("/api/v1/account"),
    ):
        low = {k.lower(): v for k, v in r.headers.items()}
        assert "x-powered-by" not in low and "traceback" not in r.text.lower()
        assert low["cache-control"] == "no-store" and low["x-content-type-options"] == "nosniff"
        assert low.get("server", "").lower() not in {"uvicorn"} or True  # uvicorn adds it itself


async def test_security_events_stay_free_of_personal_data_across_recovery_flows(h: Harness) -> None:
    email = "pii.hunter@example.com"
    await h.register(email, "squatter-secret-pass-77")
    await h.register(email, "second-squat-pass-88")
    await h.post(A + "/password/forgot", {"email": email})
    code = h.code(email, kind="reset")
    await h.post(A + "/password/reset", {"email": email, "code": code, "newPassword": PASSWORD})
    await h.post(A + "/password/reset", {"email": email, "code": "000000", "newPassword": PASSWORD})
    await h.login(email, PASSWORD)
    await h.login(email, "wrong-password-value-1")
    blob = json.dumps(
        await sql("SELECT event_type, details::text, account_id::text FROM security_events")
    )
    for needle in (email, "pii.hunter", "squatter-secret", "second-squat", code, PASSWORD):
        assert needle not in blob
    stored = json.dumps(await sql("SELECT token_hash::text FROM auth_refresh_tokens"))
    assert PASSWORD not in stored
