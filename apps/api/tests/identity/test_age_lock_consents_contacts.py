"""Phase 15: age-declaration lock, support correction, consent history, public contacts."""

import argparse
import uuid
from datetime import date
from typing import Any

import pytest
from sqlalchemy import text

from cupid_api.modules.identity import cli
from cupid_api.modules.identity.application import age_support
from tests.identity.conftest import PASSWORD, Harness, HarnessFactory

A = "/api/v1/account"
ADULT = {"birthDate": "1990-05-17", "confirmsAdult": True}
MINOR = {"birthDate": "2012-01-01", "confirmsAdult": True}


async def rows(h: Harness, sql: str, **params: Any) -> list[Any]:
    async with h.app.state.sessionmaker() as s:
        return list((await s.execute(text(sql), params)).all())


async def signed_up(h: Harness, email: str = "ana@example.com") -> tuple[str, str]:
    result = await h.signup(email)
    return result["account"]["id"], result["tokens"]["accessToken"]


async def test_underage_declaration_locks_every_later_attempt(h: Harness) -> None:
    _, token = await signed_up(h)
    first = await h.put(f"{A}/age", MINOR, token=token)
    assert (first.status_code, first.json()["code"]) == (422, "underage")
    for body in (ADULT, MINOR, {"birthDate": "nonsense!", "confirmsAdult": False}):
        r = await h.put(f"{A}/age", body, token=token)
        assert (r.status_code, r.json()["code"]) == (403, "age_declaration_locked")
    me = (await h.get(A, token=token)).json()
    assert me["ageDeclarationLocked"] is True and me["ageStatus"] == "undeclared"
    assert me["requirements"] == ["declare_age"] and me["birthDate"] is None
    events = await rows(h, "SELECT details FROM security_events WHERE event_type='age_rejected'")
    assert [e[0] for e in events] == [{"reason": "underage"}]  # no dates
    # The account can still manage consents and delete itself.
    decision = {"kind": "marketing_emails", "version": "2026-12-dev", "granted": True}
    assert (await h.put(f"{A}/consents", {"decisions": [decision]}, token=token)).status_code == 200
    r = await h.post(f"{A}/deletion", {"password": PASSWORD, "confirm": "DELETE"}, token=token)
    assert r.status_code == 202 and r.json()["receiptToken"]


@pytest.mark.parametrize(
    "raw", ["01/01/2012", "2012-1-1", "2012-02-30", "2099-01-01", " 2012-01-01", "２０１２-01-01"]
)
async def test_manipulated_dates_are_rejected_without_declaring(h: Harness, raw: str) -> None:
    _, token = await signed_up(h)
    r = await h.put(f"{A}/age", {"birthDate": raw, "confirmsAdult": True}, token=token)
    assert r.status_code == 422, r.text
    assert (await h.get(A, token=token)).json()["ageStatus"] == "undeclared"


async def correct(h: Harness, account: str, **kwargs: Any) -> age_support.CorrectionPlan:
    values: dict[str, Any] = {
        "birth_date_raw": None,
        "reason": "support_verified_error",
        "actor": "support-1",
        "unlock_age": False,
        "apply": True,
    }
    values.update(kwargs)
    async with h.app.state.sessionmaker() as s:
        return await age_support.correct_birth_date(
            s, h.app.state.account_changes, uuid.UUID(account), now=h.clock.now(), **values
        )


async def test_support_corrects_dates_unlocks_and_disables_minors(h: Harness) -> None:
    published: list[tuple[uuid.UUID, str]] = []

    async def listener(session: Any, account_id: uuid.UUID, reason: str) -> None:
        published.append((account_id, reason))

    h.app.state.account_changes.listeners.append(listener)
    account, token = await signed_up(h)
    await h.put(f"{A}/age", MINOR, token=token)

    plan = await correct(h, account, unlock_age=True, apply=False)
    assert plan.unlock and published == []
    assert (await h.get(A, token=token)).json()["ageDeclarationLocked"] is True  # dry run
    await correct(h, account, unlock_age=True, reason="support_verified_adult")
    assert (await h.put(f"{A}/age", ADULT, token=token)).status_code == 200

    published.clear()
    await correct(h, account, birth_date_raw="1991-02-03")
    assert published == [(uuid.UUID(account), "profile")]
    assert (await h.get(A, token=token)).json()["birthDate"] == "1991-02-03"

    plan = await correct(h, account, birth_date_raw="2011-02-03", reason="support_verified_minor")
    assert plan.disable
    assert (await h.get(A, token=token)).status_code == 401
    status = await rows(h, "SELECT status, age_rejected_at IS NOT NULL, birth_date FROM accounts")
    assert status == [("disabled", True, date(2011, 2, 3))]
    details = await rows(
        h,
        "SELECT details FROM security_events WHERE event_type IN"
        " ('birth_date_corrected', 'age_unlocked')",
    )
    assert len(details) == 3
    assert all(set(d[0]) == {"actor", "reason"} for d in details)


async def test_support_correction_refuses_bad_input(h: Harness) -> None:
    account, token = await signed_up(h)
    with pytest.raises(age_support.CorrectionError):
        await correct(h, account, birth_date_raw="1990-01-01")  # nothing declared yet
    await h.put(f"{A}/age", ADULT, token=token)
    for bad in (
        {"reason": "because"},
        {"actor": "someone@example.com"},
        {"birth_date_raw": "2012-01-01", "unlock_age": True},
        {},
    ):
        with pytest.raises(age_support.CorrectionError):
            await correct(h, account, **{"birth_date_raw": None, **bad})


async def test_cli_correct_birth_date_dry_run_then_confirm(
    h: Harness, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    account, token = await signed_up(h)
    await h.put(f"{A}/age", ADULT, token=token)
    monkeypatch.setattr(cli, "get_settings", lambda: h.app.state.settings)
    argv = ["correct-birth-date", "--account", account, "--date", "1988-01-01"]
    argv += ["--reason", "support_verified_error", "--actor", "support-1"]
    args = argparse.Namespace(
        command="correct-birth-date",
        account=uuid.UUID(account),
        date="1988-01-01",
        reason="support_verified_error",
        actor="support-1",
        unlock_age=False,
        confirm=False,
    )
    assert await cli._run(args) == 0
    assert "SIMULACRO" in capsys.readouterr().out
    assert (await h.get(A, token=token)).json()["birthDate"] == "1990-05-17"
    args.confirm = True
    assert await cli._run(args) == 0
    assert (await h.get(A, token=token)).json()["birthDate"] == "1988-01-01"
    assert "1988" not in capsys.readouterr().out
    args.date = "1500-01-01"
    assert await cli._run(args) == 1
    with pytest.raises(SystemExit):
        cli.main([*argv[:-4], "--reason", "nope", "--actor", "x"])


async def test_consent_history_context_pagination_and_isolation(h: Harness) -> None:
    _, token = await signed_up(h)
    await h.put(f"{A}/age", ADULT, token=token)
    for granted in (True, False):
        decision = {"kind": "marketing_emails", "version": "2026-12-dev", "granted": granted}
        await h.put(f"{A}/consents", {"decisions": [decision]}, token=token)
    seen: list[dict[str, Any]] = []
    cursor = None
    while True:
        query = "?limit=2" + (f"&cursor={cursor}" if cursor else "")
        r = await h.get(f"{A}/consents/history{query}", token=token)
        assert r.status_code == 200, r.text
        seen += r.json()["items"]
        cursor = r.json()["nextCursor"]
        if cursor is None:
            break
    assert [(i["kind"], i["status"], i["context"]) for i in seen[:3]] == [
        ("marketing_emails", "withdrawn", "account_settings"),
        ("marketing_emails", "accepted", "account_settings"),
        ("adult_declaration", "accepted", "system"),
    ]
    assert sorted(i["context"] for i in seen[3:]) == ["sign_up", "sign_up"]
    _, other = await signed_up(h, "ben@example.com")
    theirs = (await h.get(f"{A}/consents/history", token=other)).json()["items"]
    assert len(theirs) == 2
    assert (await h.get(f"{A}/consents/history?cursor=%%%", token=token)).status_code == 422
    assert (await h.get(f"{A}/consents/history")).status_code == 401


async def test_phone_sign_up_and_password_reset_contexts(h: Harness) -> None:
    await h.phone_signup()
    assert {r[0] for r in await rows(h, "SELECT context FROM consent_records")} == {"sign_up"}
    await h.register("late@example.com")
    await h.post("/api/v1/auth/password/forgot", {"email": "late@example.com"})
    r = await h.post(
        "/api/v1/auth/password/reset",
        {
            "email": "late@example.com",
            "code": h.code("late@example.com", kind="reset"),
            "newPassword": "violet-anchor-meadow-77",
        },
    )
    assert r.status_code == 204, r.text
    found = await rows(h, "SELECT context FROM consent_records WHERE status = 'withdrawn'")
    assert {r[0] for r in found} == {"password_reset"}


async def test_contacts_and_document_urls(make_harness: HarnessFactory) -> None:
    h = make_harness(contact_safety_email=None, contact_privacy_email=None)
    r = await h.get("/api/v1/legal/contacts")
    assert r.json() == {
        "safetyEmail": None,
        "privacyEmail": None,
        "childSafetyEmail": None,
        "supportUrl": None,
    }
    urls = {
        d["kind"]: d["url"] for d in (await h.get("/api/v1/legal/documents")).json()["documents"]
    }
    assert urls["terms_of_use"] == "/legal/terminos/"
    assert urls["privacy_notice"] == "/legal/privacidad/"
    assert urls["marketing_emails"] is None
    configured = make_harness(
        contact_safety_email="s@cupii.invalid",
        contact_child_safety_email="n@cupii.invalid",
        contact_support_url="https://cupii.invalid/ayuda",
        public_pages_enabled=False,
    )
    body = (await configured.get("/api/v1/legal/contacts")).json()
    assert body["safetyEmail"] == "s@cupii.invalid"
    assert body["childSafetyEmail"] == "n@cupii.invalid"
    assert body["supportUrl"] == "https://cupii.invalid/ayuda"
    documents = (await configured.get("/api/v1/legal/documents")).json()["documents"]
    assert all(d["url"] is None for d in documents)
