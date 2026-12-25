"""Phase 13 (D-04/§7): one chained journey of the closed beta, driven through HTTP only, on real
PostgreSQL.

Shortcuts, only where the product has no HTTP path: the pair-generation engine is run directly
(`bed.generate`, a background loop in production) and the moderator role is granted with the
function behind the CLI (`make admin-grant`). Chat is exercised over HTTP (the in-process ASGI
transport has no WebSocket; real sockets are covered by `tests/chat/realtime` and
`infra/e2e/chat_e2e.py`). Everything is fictitious (`@example.com`, generated images).
"""

import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from cupid_api.modules.identity.domain import documents
from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.moderation.application import grants
from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from tests.identity.conftest import PASSWORD, Harness
from tests.matchmaking.helpers import MADRID, Bed
from tests.photos.helpers import Session as Photos
from tests.photos.helpers import make_image

API = "/api/v1"
CUPIDS = ("Carla", "David", "Elena", "Fran", "Gala")  # votes needed by the support policy


@dataclass
class Person:
    h: Harness
    email: str
    id: str
    token: str

    async def get(self, path: str) -> httpx.Response:
        return await self.h.get(API + path, token=self.token)

    async def post(self, path: str, body: Any = None) -> httpx.Response:
        return await self.h.post(API + path, body, token=self.token)

    async def put(self, path: str, body: Any = None) -> httpx.Response:
        return await self.h.put(API + path, body, token=self.token)


def ok(response: httpx.Response, status: int = 200) -> Any:
    assert response.status_code == status, f"{response.status_code}: {response.text}"
    return response.json() if response.content else None


async def sign_up(h: Harness, name: str, born: str) -> Person:
    """Register → code from the in-memory mailbox → verify → sign in → declare age."""
    email = f"{name.lower()}@example.com"
    ok(await h.register(email), 202)
    ok(await h.post(f"{API}/auth/email/verify", {"email": email, "code": h.code(email)}))
    login = ok(await h.login(email))
    person = Person(h, email, login["account"]["id"], login["tokens"]["accessToken"])
    age = ok(await person.put("/account/age", {"birthDate": born, "confirmsAdult": True}))
    assert age["requirements"] == []
    return person


async def seeker(h: Harness, name: str, born: str, gender: str, wants: str) -> Person:
    """A complete, visible person looking for a partner: consent, profile, preferences, photo."""
    person = await sign_up(h, name, born)
    version = documents.BY_KIND[ConsentKind.SENSITIVE_PROFILE_DATA].version
    decision = {"kind": "sensitive_profile_data", "version": version, "granted": True}
    ok(await person.put("/account/consents", {"decisions": [decision]}))
    ok(await person.put("/me/roles", {"cupid": False, "seeking": True}))
    ok(
        await h.client.patch(
            f"{API}/me/profile",
            json={
                "basics": {"firstName": name, "cityId": MADRID, "gender": gender},
                "about": {
                    "bio": "Me gusta caminar.",
                    "occupation": "Docente",
                    "interests": ["indie_film", "climbing", "market_cooking"],
                    "lifestyle": [],
                    "traits": [],
                },
                "prompts": [{"questionId": "laugh", "answer": "Los juegos de palabras malos."}],
            },
            headers={"Authorization": f"Bearer {person.token}"},
        )
    )
    preferences = {
        "genders": [wants],
        "anyGender": False,
        "ageMin": 27,
        "ageMax": 40,
        "maxDistanceKm": 50,
    }
    ok(await person.put("/me/preferences", preferences))
    photos = Photos(h, person.token)
    data = make_image()
    slot = ok(await photos.reserve(size=len(data)), 201)
    photo_id = slot["uploadPath"].rsplit("/", 2)[-2]
    assert ok(await photos.put(photo_id, data))["processingStatus"] == "ready"
    me = ok(await person.get("/me/profile"))
    assert me["profileStatus"] == "complete"
    assert me["eligibility"]["visible"] is True
    return person


async def cupid(h: Harness, name: str) -> Person:
    person = await sign_up(h, name, "1990-05-17")
    ok(
        await h.client.patch(
            f"{API}/me/profile",
            json={"basics": {"firstName": name}},
            headers={"Authorization": f"Bearer {person.token}"},
        )
    )
    ok(await person.put("/me/roles", {"cupid": True, "seeking": False}))
    return person


async def assert_evasion_guard(bed: Bed, suspended_email: str) -> None:
    """B-01 (ADR 0028): signing up again with the email of an account deleted while suspended is
    refused while the suspension is in force: the same 202 as any sign-up, but no account and
    no verification code; the guard keeps only a digest tied to the restriction."""
    guards = await bed.sql(
        "SELECT g.identifier_kind, g.expires_at, r.kind, r.ends_at FROM evasion_guards g"
        " JOIN account_restrictions r ON r.id = g.restriction_id WHERE g.status = 'active'"
    )
    assert len(guards) == 1
    kind, expires_at, restriction_kind, ends_at = guards[0]
    assert (kind, restriction_kind) == ("email", "suspension")
    assert expires_at > ends_at  # retention after the end (provisional, pending legal review)
    stored = await bed.scalar(
        "SELECT count(*) FROM evasion_guards WHERE position(:e in encode(digest, 'escape')) > 0",
        e=suspended_email,
    )
    assert stored == 0  # never the address itself
    before = len(bed.h.mails_to(suspended_email))
    variant = f"  {suspended_email.upper()} "
    for email in (suspended_email, variant):
        r = await bed.h.register(email)
        assert r.status_code == 202, r.text
    assert len(bed.h.mails_to(suspended_email)) == before  # no code was sent
    assert (
        await bed.scalar("SELECT count(*) FROM accounts WHERE email = :e", e=suspended_email) == 0
    )


async def test_closed_beta_journey(bed: Bed) -> None:
    h = bed.h
    # -- 1. accounts, profiles, preferences, photos ---------------------------------------------
    ana = await seeker(h, "Ana", "1994-05-17", "woman", "man")
    ben = await seeker(h, "Ben", "1993-02-01", "man", "woman")
    cupids = [await cupid(h, name) for name in CUPIDS]

    # -- 2. candidate pair, then Cupids vote until the cycle is supported -----------------------
    await bed.generate()
    pair = await bed.pair_status(uuid.UUID(ana.id), uuid.UUID(ben.id))
    assert pair is not None and pair.status == "active"
    for voter in cupids:
        items = ok(await voter.post("/cupid/assignments", {"want": 3}))["items"]
        assert [sorted((i["first"]["firstName"], i["second"]["firstName"])) for i in items] == [
            ["Ana", "Ben"]
        ]
        vote = {"decision": "fit", "operationId": str(uuid.uuid4())}
        path = f"/cupid/assignments/{items[0]['id']}/evaluation"
        assert ok(await voter.post(path, vote), 201)["replayed"] is False
        assert ok(await voter.post(path, vote))["replayed"] is True
    assert await bed.scalar("SELECT count(*) FROM evaluations") == len(CUPIDS)

    # -- 3. both get the recommendation; both say «Me interesa»; exactly one match --------------
    feed_a = ok(await ana.get("/recommendations"))["items"]
    feed_b = ok(await ben.get("/recommendations"))["items"]
    assert len(feed_a) == len(feed_b) == 1
    rec_a, rec_b = feed_a[0]["id"], feed_b[0]["id"]
    ok(await ana.post(f"/recommendations/{rec_a}/view"))
    accept_a = {"decision": "interested", "operationId": str(uuid.uuid4())}
    assert (
        ok(await ana.post(f"/recommendations/{rec_a}/decision", accept_a), 201)["matchId"] is None
    )
    assert ok(await ana.get("/matches"))["items"] == []
    accept_b = {"decision": "interested", "operationId": str(uuid.uuid4())}
    first = ok(await ben.post(f"/recommendations/{rec_b}/decision", accept_b), 201)
    match_id = first["matchId"]
    assert match_id
    retry = ok(await ben.post(f"/recommendations/{rec_b}/decision", accept_b))
    assert retry["replayed"] is True and retry["matchId"] == match_id
    assert await bed.scalar("SELECT count(*) FROM matches") == 1

    # -- 4. chat: available, send/receive, idempotency, read state, recovery, third party -------
    for person in (ana, ben):
        assert [c["id"] for c in ok(await person.get("/conversations"))["items"]] == [match_id]
    base = f"/conversations/{match_id}"
    message = {"clientMessageId": str(uuid.uuid4()), "body": "Hola, ¿qué tal?"}
    ok(await ana.post(f"{base}/messages", message), 201)
    ok(await ana.post(f"{base}/messages", message))  # retry: the same message, not a new one
    assert await bed.scalar("SELECT count(*) FROM chat_messages") == 1
    history = ok(await ben.get(f"{base}/messages"))["items"]
    assert [(m["body"], m["sentByMe"]) for m in history] == [(message["body"], False)]
    assert ok(await ben.get(base))["unreadCount"] == 1
    ok(await ben.post(f"{base}/read", {"upToSeq": history[0]["seq"]}))
    assert ok(await ben.get(base))["unreadCount"] == 0
    assert ok(await ana.get(base))["otherReadSeq"] == history[0]["seq"]
    reply = {"clientMessageId": str(uuid.uuid4()), "body": "¡Muy bien!"}
    ok(await ben.post(f"{base}/messages", reply), 201)
    missed = ok(await ana.get(f"{base}/messages?after={history[0]['seq']}"))["items"]
    assert [m["body"] for m in missed] == [reply["body"]]
    third = cupids[0]
    assert (await third.get(base)).status_code == 404
    assert (await third.get(f"{base}/messages")).status_code == 404
    intrusion = {"clientMessageId": str(uuid.uuid4()), "body": "intrusión"}
    assert (await third.post(f"{base}/messages", intrusion)).status_code == 404

    # -- 5. block: the chat disappears for both, the match ends ---------------------------------
    handle = {"kind": "match", "id": match_id}
    block = {"target": handle, "operationId": str(uuid.uuid4())}
    ok(await ana.post("/safety/blocks", block), 201)
    for person in (ana, ben):
        assert (await person.get(base)).status_code == 410
        assert (await person.get(f"{base}/messages")).status_code == 410
        late = {"clientMessageId": str(uuid.uuid4()), "body": "¿sigues?"}
        assert (await person.post(f"{base}/messages", late)).status_code == 410
        assert ok(await person.get("/matches"))["items"] == []
        assert ok(await person.get("/conversations"))["items"] == []

    # -- 6. report, then suspension through the moderation API ----------------------------------
    report = {"target": handle, "category": "harassment", "operationId": str(uuid.uuid4())}
    ok(await ana.post("/reports", report), 201)
    staff = await sign_up(h, "Supervisora", "1985-01-01")
    async with bed.sm() as s:
        await grants.grant(s, uuid.UUID(staff.id), AdminRole.SUPERVISOR, bed.now, note="e2e")
        await s.commit()
    cases = ok(await staff.get("/admin/cases"))["items"]
    assert len(cases) == 1
    case_path = f"/admin/cases/{cases[0]['id']}"
    ok(await staff.post(f"{case_path}/assign", {"assignee": "me"}))
    version = ok(await staff.get(case_path))["case"]["version"]
    action = {
        "kind": "suspension_temporary",
        "reasonCode": "harassment",
        "durationHours": 72,
        "expectedVersion": version,
        "confirm": True,
    }
    ok(await staff.post(f"{case_path}/actions", action), 201)

    # -- 7. suspended: sessions revoked, protected routes closed, rights kept -------------------
    assert (await ben.get("/me/profile")).status_code == 401
    assert (await ben.get("/conversations")).status_code == 401
    again = ok(await h.login(ben.email))
    ben.token = again["tokens"]["accessToken"]
    for method, path in (
        ("get", "/recommendations"),
        ("get", "/conversations"),
        ("get", "/matches"),
        ("get", "/me/profile"),
    ):
        response = await (ben.get(path) if method == "get" else ben.post(path))
        assert response.status_code == 403, f"{path}: {response.status_code} {response.text}"
    assert (await ben.post("/cupid/assignments", {"want": 1})).status_code == 403
    assert ok(await ben.get("/safety/status"))["suspended"] is True
    ok(await ben.get("/me/measures"))

    # -- 8. the suspended person can still delete the account -----------------------------------
    deletion = {"password": PASSWORD, "confirm": "DELETE"}
    ok(await ben.post("/account/deletion", deletion), 202)
    assert (await h.login(ben.email)).status_code == 401
    assert await bed.scalar("SELECT count(*) FROM accounts WHERE email = :e", e=ben.email) == 0
    await assert_evasion_guard(bed, ben.email)
