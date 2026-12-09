import httpx

from tests.identity.conftest import ORIGIN, PASSWORD, WEB, Harness, HarnessFactory

REFRESH = "/api/v1/auth/refresh"
COOKIE = "cupii_rt"


def _cookie_header(response: httpx.Response) -> str:
    values = [v for v in response.headers.get_list("set-cookie") if v.startswith(f"{COOKIE}=")]
    assert len(values) == 1, response.headers.get_list("set-cookie")
    return values[0]


def _cookie_value(response: httpx.Response) -> str:
    return _cookie_header(response).split(";", 1)[0].split("=", 1)[1]


async def _web_login(h: Harness) -> httpx.Response:
    await h.signup()
    h.client.cookies.clear()
    r = await h.login(headers=WEB)
    assert r.status_code == 200
    return r


async def test_web_login_sets_httponly_strict_cookie_and_null_body_token(h: Harness) -> None:
    r = await _web_login(h)
    assert r.json()["tokens"]["refreshToken"] is None
    header = _cookie_header(r).lower()
    assert "httponly" in header
    assert "samesite=strict" in header
    assert "path=/api/v1/auth" in header
    assert "max-age=7776000" in header or "max-age=2592000" in header
    assert "secure" not in header.split("; ")[1:]  # test env: auth_cookie_secure=false explicit


async def test_cookie_is_secure_by_default(make_harness: HarnessFactory) -> None:
    h = make_harness(auth_cookie_secure=True)
    await h.signup()
    r = await h.login(headers=WEB)
    assert "; secure" in _cookie_header(r).lower()


async def test_native_client_never_gets_a_cookie(h: Harness) -> None:
    result = await h.signup()
    assert result["tokens"]["refreshToken"]
    r = await h.login()
    assert not r.headers.get_list("set-cookie")
    assert r.json()["tokens"]["refreshToken"]


async def test_web_verify_email_and_oidc_set_cookie(h: Harness) -> None:
    await h.register()
    v = await h.post(
        "/api/v1/auth/email/verify",
        {"email": "ana@example.com", "code": h.code("ana@example.com")},
        headers=WEB,
    )
    assert v.json()["tokens"]["refreshToken"] is None
    assert _cookie_value(v)
    o = await h.oidc(headers=WEB)
    assert o.json()["tokens"]["refreshToken"] is None
    assert _cookie_value(o)


async def test_refresh_with_cookie_rotates_cookie(h: Harness) -> None:
    login = await _web_login(h)
    old = _cookie_value(login)
    r = await h.post(REFRESH, None, headers=WEB, cookies={COOKIE: old})
    assert r.status_code == 200
    assert r.json()["tokens"]["refreshToken"] is None
    assert _cookie_value(r) != old
    reuse = await h.post(REFRESH, None, headers=WEB, cookies={COOKIE: old})
    assert reuse.status_code == 409  # within grace


async def test_cookie_refresh_requires_web_header_and_allowed_origin(h: Harness) -> None:
    login = await _web_login(h)
    cookie = {COOKIE: _cookie_value(login)}
    cases = [
        {"Origin": ORIGIN},  # no X-Cupii-Client
        {"X-Cupii-Client": "native", "Origin": ORIGIN},
        {"X-Cupii-Client": "web"},  # no Origin
        {"X-Cupii-Client": "web", "Origin": "https://evil.example.com"},
        {"X-Cupii-Client": "web", "Origin": "null"},
        {"X-Cupii-Client": "web", "Origin": ORIGIN + ".evil.com"},
        {},
    ]
    for headers in cases:
        r = await h.post(REFRESH, None, headers=headers, cookies=cookie)
        assert r.status_code == 403, headers
        assert r.json()["code"] == "csrf_check_failed"
    # Nothing was rotated by the rejected attempts.
    ok = await h.post(REFRESH, None, headers=WEB, cookies=cookie)
    assert ok.status_code == 200


async def test_body_token_does_not_need_csrf_headers(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    r = await h.post(REFRESH, {"refreshToken": t["refreshToken"]})
    assert r.status_code == 200


async def test_body_token_wins_over_cookie(h: Harness) -> None:
    t = (await h.signup())["tokens"]
    r = await h.post(REFRESH, {"refreshToken": t["refreshToken"]}, cookies={COOKIE: "stale-junk"})
    assert r.status_code == 200


async def test_invalid_cookie_clears_it(h: Harness) -> None:
    r = await h.post(REFRESH, None, headers=WEB, cookies={COOKIE: "junk-token"})
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_refresh_token"
    header = _cookie_header(r).lower()
    assert "max-age=0" in header
    assert "path=/api/v1/auth" in header


async def test_revoked_session_clears_cookie(h: Harness) -> None:
    login = await _web_login(h)
    cookie = _cookie_value(login)
    await h.post("/api/v1/auth/logout", None, headers=WEB, cookies={COOKIE: cookie})
    r = await h.post(REFRESH, None, headers=WEB, cookies={COOKIE: cookie})
    assert r.status_code == 401
    assert r.json()["code"] == "session_revoked"
    assert "max-age=0" in _cookie_header(r).lower()


async def test_logout_with_cookie_clears_and_revokes(h: Harness) -> None:
    login = await _web_login(h)
    access = login.json()["tokens"]["accessToken"]
    r = await h.post(
        "/api/v1/auth/logout", None, headers=WEB, cookies={COOKIE: _cookie_value(login)}
    )
    assert r.status_code == 204
    assert "max-age=0" in _cookie_header(r).lower()
    assert (await h.get("/api/v1/account", token=access)).status_code == 401


async def test_logout_with_cookie_is_csrf_protected(h: Harness) -> None:
    login = await _web_login(h)
    cookie = {COOKIE: _cookie_value(login)}
    r = await h.post(
        "/api/v1/auth/logout", None, headers={"Origin": "https://evil.example.com"}, cookies=cookie
    )
    assert r.status_code == 403
    assert (
        await h.get("/api/v1/account", token=login.json()["tokens"]["accessToken"])
    ).status_code == 200


async def test_logout_without_anything_still_clears_cookie(h: Harness) -> None:
    r = await h.post("/api/v1/auth/logout", None, headers=WEB)
    assert r.status_code == 204
    assert "max-age=0" in _cookie_header(r).lower()


async def test_web_sessions_are_listed_as_web(h: Harness) -> None:
    login = await _web_login(h)
    sessions = (
        await h.get("/api/v1/account/sessions", token=login.json()["tokens"]["accessToken"])
    ).json()
    web = [s for s in sessions["sessions"] if s["clientType"] == "web"]
    assert len(web) == 1
    assert web[0]["current"] is True
    assert web[0]["deviceLabel"].startswith("Navegador")


async def test_cors_preflight_allows_credentials_for_configured_origin_only(h: Harness) -> None:
    ok = await h.client.options(
        REFRESH,
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-cupii-client",
        },
    )
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == ORIGIN
    assert ok.headers["access-control-allow-credentials"] == "true"
    assert "x-cupii-client" in ok.headers["access-control-allow-headers"].lower()
    bad = await h.client.options(
        REFRESH,
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-cupii-client",
        },
    )
    assert "access-control-allow-origin" not in bad.headers
    actual = await h.client.post(REFRESH, json={}, headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in actual.headers


async def test_login_still_works_for_web_with_password_only(h: Harness) -> None:
    await h.signup()
    bad = await h.login(password="wrong-wrong-wrong-1", headers=WEB)
    assert bad.status_code == 401
    assert not bad.headers.get_list("set-cookie")
    assert PASSWORD
