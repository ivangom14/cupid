"""Privacy of the profile API: no personal data in logs, errors or other accounts' responses."""

import logging

import pytest

from tests.profiles.conftest import ABOUT, BASICS, PREFS, User, make_user


async def test_profile_content_never_reaches_the_logs(
    user: User, caplog: pytest.LogCaptureFixture
) -> None:
    await user.consent()
    with caplog.at_level(logging.DEBUG):
        await user.patch(
            {
                "basics": BASICS | {"firstName": "Zacarías"},
                "about": ABOUT | {"bio": "texto-privado-único"},
            }
        )
        await user.put("/preferences", PREFS)
        await user.patch({"about": {"bio": "x" * 5000}})  # 422 path
        await user.put("/onboarding-draft", {"step": "about", "values": {"bio": "borrador-único"}})
    logged = "\n".join(r.getMessage() for r in caplog.records)
    for secret in ("Zacarías", "texto-privado-único", "borrador-único", "1990-05-17"):
        assert secret not in logged


async def test_validation_errors_do_not_echo_the_input(user: User) -> None:
    r = await user.patch({"about": {"bio": "x" * 301, "interests": ["valor-secreto"]}})
    assert r.status_code == 422
    assert "valor-secreto" not in r.text
    extra = await user.patch({"basics": {"firstName": "Ana", "birthDate": "1999-09-09"}})
    assert extra.status_code == 422
    assert "1999-09-09" not in extra.text


async def test_other_accounts_never_see_private_data(h: object, user: User) -> None:
    from tests.identity.conftest import Harness

    assert isinstance(h, Harness)
    await user.consent()
    await user.patch({"basics": BASICS, "about": ABOUT})
    await user.put("/preferences", PREFS)
    other = await make_user(h, "otra@example.com")
    for path in ("/profile", "/profile/preview", "/onboarding-draft"):
        r = await other.get(path)
        text = r.text
        for private in ("Ana", "woman", "Diseñadora", "Madrid"):
            assert private not in text, (path, private)


async def test_route_ids_cannot_target_another_account(h: object, user: User) -> None:
    from tests.identity.conftest import Harness

    assert isinstance(h, Harness)
    other = await make_user(h, "otra@example.com")
    await other.patch({"basics": {"firstName": "Otra"}})
    # There is no account id anywhere in the API: attempts to add one are rejected or ignored.
    for path in (f"/profile/{other.id}", f"/{other.id}/profile", f"/profile?accountId={other.id}"):
        r = await h.get(f"/api/v1/me{path}", token=user.token)
        assert r.status_code in (404, 405, 200)
        if r.status_code == 200:
            assert "Otra" not in r.text
    r = await user.patch({"basics": {"firstName": "Ana"}, "accountId": other.id})
    assert r.status_code == 422
    assert (await other.get("/profile")).json()["basics"]["firstName"] == "Otra"
