from typing import Annotated

from fastapi import Depends

from cupid_api.modules.identity.application.dependencies import (
    current_account,
    require_ready_account,
)
from cupid_api.modules.identity.application.service import AuthenticatedAccount
from tests.identity.conftest import Harness

DEV_USER = "0b0c1f0e-6c1d-4f5b-9a63-0f6a4c1f3b11"


def _mount_probe_routes(h: Harness) -> None:
    async def current(
        auth: Annotated[AuthenticatedAccount, Depends(current_account)],
    ) -> dict[str, str]:
        return {"id": str(auth.account.id)}

    async def ready(
        auth: Annotated[AuthenticatedAccount, Depends(require_ready_account)],
    ) -> dict[str, str]:
        return {"id": str(auth.account.id)}

    h.app.add_api_route("/_t/current", current, methods=["GET"])
    h.app.add_api_route("/_t/ready", ready, methods=["GET"])


async def test_current_account_dependency(h: Harness) -> None:
    _mount_probe_routes(h)
    assert (await h.get("/_t/current")).status_code == 401
    result = await h.signup()
    r = await h.get("/_t/current", token=result["tokens"]["accessToken"])
    assert r.status_code == 200
    assert r.json()["id"] == result["account"]["id"]


async def test_require_ready_account_blocks_pending_requirements(h: Harness) -> None:
    _mount_probe_routes(h)
    assert (await h.get("/_t/ready")).status_code == 401
    result = await h.signup()  # verified but age undeclared
    token = result["tokens"]["accessToken"]
    r = await h.get("/_t/ready", token=token)
    assert r.status_code == 403
    assert r.json()["code"] == "account_requirements_pending"
    await h.put(
        "/api/v1/account/age", {"birthDate": "1990-05-17", "confirmsAdult": True}, token=token
    )
    assert (await h.get("/_t/ready", token=token)).status_code == 200


async def test_unverified_account_is_not_ready(h: Harness) -> None:
    _mount_probe_routes(h)
    await h.register()
    # No session can exist before verification, so there is no token to present.
    assert (await h.login()).status_code == 403
    assert (await h.get("/_t/ready")).status_code == 401


async def test_pending_account_can_still_use_account_endpoints(h: Harness) -> None:
    token = (await h.signup())["tokens"]["accessToken"]
    assert (await h.get("/api/v1/account", token=token)).status_code == 200
    assert (await h.get("/api/v1/account/sessions", token=token)).status_code == 200


# ---------------------------------------------------------------- sandbox isolation
async def test_dev_header_never_authenticates_account_routes(h: Harness) -> None:
    headers = {"X-Dev-User-Id": DEV_USER}
    for method, path in (
        ("GET", "/api/v1/account"),
        ("GET", "/api/v1/account/sessions"),
        ("PUT", "/api/v1/account/age"),
        ("POST", "/api/v1/account/deletion"),
        ("PUT", "/api/v1/account/password"),
    ):
        r = await h.client.request(method, path, headers=headers, json={})
        assert r.status_code == 401, path
        assert r.json()["code"] == "not_authenticated"


async def test_dev_header_does_not_override_the_real_token_identity(h: Harness) -> None:
    result = await h.signup()
    r = await h.get(
        "/api/v1/account",
        token=result["tokens"]["accessToken"],
        headers={"X-Dev-User-Id": DEV_USER},
    )
    assert r.status_code == 200
    assert r.json()["id"] == result["account"]["id"]


async def test_dev_header_with_real_account_id_gives_nothing(h: Harness) -> None:
    result = await h.signup()
    r = await h.get("/api/v1/account", headers={"X-Dev-User-Id": result["account"]["id"]})
    assert r.status_code == 401


ME_ROUTES = (
    ("GET", "/api/v1/me/profile"),
    ("PATCH", "/api/v1/me/profile"),
    ("PUT", "/api/v1/me/roles"),
    ("PUT", "/api/v1/me/preferences"),
    ("GET", "/api/v1/me/profile/preview"),
    ("GET", "/api/v1/me/onboarding-draft"),
    ("PUT", "/api/v1/me/onboarding-draft"),
    ("DELETE", "/api/v1/me/onboarding-draft"),
    ("GET", "/api/v1/me/photos"),
)


async def test_me_routes_require_a_token_and_ignore_the_dev_header(h: Harness) -> None:
    """The Phase 2 sandbox is gone (ADR 0015): `X-Dev-User-Id` grants nothing anywhere."""
    result = await h.signup()
    for header in ({}, {"X-Dev-User-Id": DEV_USER}, {"X-Dev-User-Id": result["account"]["id"]}):
        for method, path in ME_ROUTES:
            r = await h.client.request(method, path, headers=header, json={})
            assert r.status_code == 401, (method, path, header)
            assert r.json()["code"] == "not_authenticated"


async def test_me_routes_reject_pending_accounts(h: Harness) -> None:
    token = (await h.signup())["tokens"]["accessToken"]  # verified, age undeclared
    for method, path in ME_ROUTES:
        r = await h.client.request(
            method, path, headers={"Authorization": f"Bearer {token}"}, json={}
        )
        assert r.status_code == 403, (method, path)
        assert r.json()["code"] == "account_requirements_pending"


async def test_dev_header_does_not_change_the_token_identity_on_me_routes(h: Harness) -> None:
    mine = await h.ready_user("mine@example.com")
    other = await h.ready_user("other@example.com")
    r = await h.get(
        "/api/v1/me/profile",
        token=mine["tokens"]["accessToken"],
        headers={"X-Dev-User-Id": other["account"]["id"]},
    )
    assert r.status_code == 200
    assert r.json()["profileStatus"] == "not_started"


async def test_openapi_documents_identity_routes_and_bearer_scheme(h: Harness) -> None:
    spec = (await h.get("/api/v1/openapi.json")).json()
    for path in (
        "/api/v1/auth/register",
        "/api/v1/auth/refresh",
        "/api/v1/account",
        "/api/v1/legal/documents",
    ):
        assert path in spec["paths"]
    assert "HTTPBearer" in spec["components"]["securitySchemes"]
