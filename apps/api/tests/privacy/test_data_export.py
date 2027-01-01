"""`POST /account/data-export`: confirmation, limits, own data only (nothing of anybody else)."""

import json
import uuid
from typing import Any

import httpx
import pytest

from cupid_api.modules.identity.application import privacy_facts
from tests.chat.helpers import connected, send
from tests.evaluations.helpers import vote_new
from tests.identity.conftest import PASSWORD, Harness
from tests.matchmaking.helpers import ApiUser, Bed
from tests.safety.helpers import block_body

pytestmark = pytest.mark.db

PATH = "/api/v1/account/data-export"
SECTIONS = {
    "identity",
    "profiles",
    "photos",
    "matchmaking",
    "evaluations",
    "connections",
    "chat",
    "safety",
    "moderation",
    "reputation",
    "notifications",
}
BEN_PHONE = "+34699111222"
PUSH_TOKEN = "ExponentPushToken[privacy-test-token-0001]"
PUSH_HASH = "ab" * 32


async def export(h: Harness, token: str, password: str | None = PASSWORD) -> httpx.Response:
    return await h.post(PATH, {"password": password}, token=token)


async def scenario(bed: Bed) -> tuple[ApiUser, ApiUser, str, dict[str, str]]:
    """Ana and Ben matched and chatting; data of both in most modules. Returns Ana, Ben, the match
    id and the values that must never appear in Ana's export."""
    ana, ben, match_id = await connected(bed)
    await bed.sql(
        "UPDATE accounts SET phone = :p, phone_verified_at = now() WHERE id = :a",
        p=BEN_PHONE,
        a=ben.id,
    )
    await bed.sql("UPDATE profiles SET first_name = 'Bartolome' WHERE account_id = :a", a=ben.id)
    assert (await send(ana, match_id, "mensaje-propio-de-ana")).status_code == 201
    assert (await send(ben, match_id, "secreto-de-ben-uno")).status_code == 201
    assert (await send(ben, match_id, "secreto-de-ben-dos")).status_code == 201

    # Ben reports Ana; Ana reports Ben; then Ana blocks Ben.
    for who, description in ((ben, "denuncia-secreta-de-ben"), (ana, "mi-denuncia")):
        r = await who.post(
            "/reports",
            {
                "target": {"kind": "match", "id": match_id},
                "category": "harassment",
                "description": description,
                "operationId": str(uuid.uuid4()),
            },
        )
        assert r.status_code == 201, r.text
    r = await ana.post("/safety/blocks", block_body("match", uuid.UUID(match_id)))
    assert r.status_code == 201, r.text
    await bed.sql(
        "INSERT INTO moderation_actions (id, account_id, kind, reason_code, status, starts_at,"
        " policy_version, justification) VALUES (gen_random_uuid(), :a, 'warning', 'harassment',"
        " 'completed', :t, 'mod-2', 'justificacion-interna-reservada')",
        a=ana.id,
        t=bed.now,
    )

    # Ana votes, as Cupid, on a pair of two other people.
    bed.config(on_demand_seeds=0)
    others = [
        await bed.person("Wanda"),
        await bed.person("Marco", gender="man", genders=("woman",)),
    ]
    await bed.generate()
    await bed.sql("UPDATE profiles SET is_cupid = true WHERE account_id = :a", a=ana.id)
    await vote_new(bed, ana.id, "no_fit")

    await bed.sql(
        "INSERT INTO notification_devices (id, account_id, provider, platform, token, token_hash,"
        " permission, push_enabled, status, created_at, updated_at, last_seen_at)"
        " VALUES (gen_random_uuid(), :a, 'expo', 'ios', :tk, :h, 'granted', true, 'active',"
        " :t, :t, :t)",
        a=ana.id,
        tk=PUSH_TOKEN,
        h=PUSH_HASH,
        t=bed.now,
    )
    for side, value in (("low", "positive"), ("high", "positive")):
        await bed.sql(
            "INSERT INTO reputation_feedback (match_id, side, value, created_at, updated_at)"
            " VALUES (:m, :s, :v, :t, :t)",
            m=uuid.UUID(match_id),
            s=side,
            v=value,
            t=bed.now,
        )

    forbidden = {
        "ben id": str(ben.id),
        "ben email": ben.email,
        "ben phone": BEN_PHONE,
        "ben name": "Bartolome",
        "ben message 1": "secreto-de-ben-uno",
        "ben message 2": "secreto-de-ben-dos",
        "report about ana": "denuncia-secreta-de-ben",
        "justification": "justificacion-interna-reservada",
        "push token": "privacy-test-token",
        "push token hash": PUSH_HASH,
        "wanda": str(others[0]),
        "marco": str(others[1]),
        "password hash": "$argon2",
    }
    for i, (key,) in enumerate(await bed.sql("SELECT storage_key FROM profile_photos")):
        forbidden[f"storage key {i}"] = key
    for i, (digest,) in enumerate(
        await bed.sql("SELECT encode(token_hash, 'hex') FROM auth_refresh_tokens")
    ):
        forbidden[f"refresh hash {i}"] = digest
    for i, (case_id,) in enumerate(await bed.sql("SELECT id FROM moderation_cases")):
        forbidden[f"case {i}"] = str(case_id)
    return ana, ben, match_id, forbidden


async def test_requires_authentication(h: Harness) -> None:
    r = await h.client.post(PATH, json={})
    assert r.status_code == 401
    assert r.json()["code"] == "not_authenticated"


async def test_export_has_own_data_and_nothing_of_others(bed: Bed) -> None:
    ana, _ben, match_id, forbidden = await scenario(bed)
    r = await export(bed.h, ana.token)
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    day = bed.now.date().isoformat()
    assert r.headers["content-disposition"] == f'attachment; filename="cupii-datos-{day}.json"'
    for label, value in forbidden.items():
        assert value not in r.text, label

    body = r.json()
    assert body["formatVersion"] == "export-1" and body["generatedAt"]
    s: dict[str, Any] = body["sections"]
    assert set(s) == SECTIONS
    assert s["identity"]["account"]["email"] == ana.email
    assert s["identity"]["account"]["birthDate"] == "1990-05-17"
    assert s["identity"]["signInMethods"] == {"password": True, "providers": []}
    assert s["identity"]["sessions"][0]["createdAt"]
    assert {c["kind"] for c in s["identity"]["consents"]} >= {"terms_of_use", "privacy_notice"}
    assert s["identity"]["securityEvents"]
    assert s["profiles"]["profile"]["firstName"] == "Ana"
    assert s["profiles"]["profile"]["locality"]["name"] == "Madrid"
    assert s["profiles"]["preferences"]["genders"] == ["man"]
    assert s["profiles"]["interests"] == ["sport", "reading"]
    assert [p["status"] for p in s["photos"]["photos"]] == ["ready"]
    assert s["matchmaking"]["note"]
    assert [v["decision"] for v in s["evaluations"]["votes"]] == ["no_fit"]
    assert set(s["evaluations"]["votes"][0]) == {"decision", "createdAt", "cycle"}
    assert [x["decision"] for x in s["connections"]["recommendations"]] == ["interested"]
    (match,) = s["connections"]["matches"]
    assert match["id"] == match_id and match["status"] == "inactive" and match["endedByMe"]
    assert match["endedAt"]  # her own ending is dated
    assert [m["body"] for m in s["chat"]["sentMessages"]] == ["mensaje-propio-de-ana"]
    assert [c["receivedMessageCount"] for c in s["chat"]["conversations"]] == [2]
    assert len(s["safety"]["blocksMade"]) == 1
    assert [x["category"] for x in s["moderation"]["reportsMade"]] == ["harassment"]
    assert [(m["kind"], m["reasonCode"]) for m in s["moderation"]["measures"]] == [
        ("warning", "harassment")
    ]
    assert s["reputation"]["feedbackGiven"] == {"positive": 1}  # only Ana's side
    assert [d["platform"] for d in s["notifications"]["devices"]] == ["ios"]
    assert all(section.get("truncated") is not True for section in s.values())
    assert await bed.scalar(
        "SELECT details::text FROM security_events WHERE event_type = 'data_exported'"
    ) == json.dumps({})


async def test_password_is_required_and_checked(h: Harness) -> None:
    token = (await h.signup())["tokens"]["accessToken"]
    for password in (None, "not-the-password-123"):
        r = await export(h, token, password)
        assert r.status_code == 401 and r.json()["code"] == "invalid_credentials", r.text


async def test_guessing_the_password_is_throttled(h: Harness) -> None:
    token = (await h.signup())["tokens"]["accessToken"]
    for _ in range(5):
        assert (await export(h, token, "wrong-password-123")).status_code == 401
    r = await export(h, token)  # even the right password has to wait
    assert r.status_code == 429 and r.json()["code"] == "rate_limited", r.text


async def test_passwordless_account_needs_a_recent_sign_in(h: Harness) -> None:
    tokens = (await h.phone_signup())["tokens"]
    token = tokens["accessToken"]
    r = await export(h, token, None)
    assert r.status_code == 200, r.text
    assert r.json()["sections"]["identity"]["account"]["phone"]
    h.clock.advance(minutes=11)
    # A refreshed access token keeps the age of the sign-in (the session), so it is not enough.
    refreshed = await h.post("/api/v1/auth/refresh", {"refreshToken": tokens["refreshToken"]})
    assert refreshed.status_code == 200, refreshed.text
    token = refreshed.json()["tokens"]["accessToken"]
    r = await export(h, token, None)
    assert r.status_code == 403 and r.json()["code"] == "reauthentication_required", r.text


async def test_three_exports_per_day(h: Harness) -> None:
    await h.signup()
    token = (await h.login("ana@example.com")).json()["tokens"]["accessToken"]
    for _ in range(3):
        assert (await export(h, token)).status_code == 200
    r = await export(h, token)
    assert r.status_code == 429 and r.json()["code"] == "rate_limited", r.text
    assert int(r.headers["retry-after"]) > 0
    h.clock.advance(hours=24, minutes=1)
    token = (await h.login("ana@example.com")).json()["tokens"]["accessToken"]
    assert (await export(h, token)).status_code == 200


async def test_account_with_pending_requirements_and_suspension_can_export(bed: Bed) -> None:
    result = await bed.h.signup()  # no age declared: not "ready"
    assert result["account"]["requirements"]
    token = result["tokens"]["accessToken"]
    r = await export(bed.h, token)
    assert r.status_code == 200, r.text
    assert r.json()["sections"]["profiles"]["profile"] is None
    await bed.sql(
        "INSERT INTO account_restrictions (id, account_id, kind, status, starts_at, policy_version)"
        " VALUES (gen_random_uuid(), :a, 'suspension', 'active', :s, 'saf-1')",
        a=uuid.UUID(result["account"]["id"]),
        s=bed.now,
    )
    r = await export(bed.h, token)
    assert r.status_code == 200, r.text
    assert [x["kind"] for x in r.json()["sections"]["safety"]["restrictions"]] == ["suspension"]


async def test_long_lists_are_capped_and_flagged(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = (await h.signup())["tokens"]["accessToken"]
    monkeypatch.setattr(privacy_facts, "SECTION_LIMIT", 1)
    r = await export(h, token)
    assert r.status_code == 200, r.text
    identity = r.json()["sections"]["identity"]
    assert len(identity["consents"]) == 1 and identity["truncated"] is True


async def test_documented_in_openapi(h: Harness) -> None:
    schema = (await h.client.get("/api/v1/openapi.json")).json()
    operation = schema["paths"][PATH]["post"]
    assert "429" in operation["responses"]
    assert "DataExport" in json.dumps(operation["responses"]["200"])


async def test_an_ending_by_the_other_person_is_not_dated(bed: Bed) -> None:
    """Second security review (Phase 15): Ben's export does not date Ana's ending (ADR 0020)."""
    _ana, ben, match_id, _forbidden = await scenario(bed)
    r = await export(bed.h, ben.token)
    assert r.status_code == 200, r.text
    (match,) = r.json()["sections"]["connections"]["matches"]
    assert match["id"] == match_id and match["status"] == "inactive"
    assert match["endedByMe"] is False and match["endedAt"] is None
