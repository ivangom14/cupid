"""Shared helpers of the Phase 8 security suite (fictitious people, real services, real HTTP)."""

import json
import re
import uuid
from datetime import datetime
from typing import Any

from cupid_api.modules.moderation.application import grants
from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from tests.connections.factory import Opp, api_pair, make_api_person, make_opp_between
from tests.matchmaking.helpers import ApiUser, Bed

__all__ = [
    "ADMIN",
    "UUID_RE",
    "Trio",
    "admin_get",
    "admin_post",
    "block",
    "grant_role",
    "noise_free",
    "op",
    "open_case_about",
    "problem",
    "report",
    "revoke_role",
    "sql",
    "trio",
]

ADMIN = "/admin"
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def op() -> str:
    return str(uuid.uuid4())


def problem(r: Any) -> dict[str, Any]:
    data: dict[str, Any] = dict(r.json())
    for key in ("instance", "requestId", "traceId"):
        data.pop(key, None)
    return data


def noise_free(doc: Any) -> Any:
    """A response without per-request noise (signed URLs, timestamps, ids that are per-row)."""
    skip = {"urls", "mediaExpiresAt", "recordedAt", "viewedAt", "deliveredAt", "createdAt"}
    if isinstance(doc, dict):
        return {k: noise_free(v) for k, v in doc.items() if k not in skip}
    if isinstance(doc, list):
        return [noise_free(v) for v in doc]
    return doc


async def sql(bed: Bed, statement: str, **params: Any) -> list[Any]:
    return await bed.sql(statement, **params)


async def grant_role(bed: Bed, user: ApiUser, role: AdminRole) -> None:
    async with bed.sm() as s:
        await grants.grant(s, user.id, role, bed.now, note="phase8 test")
        await s.commit()


async def revoke_role(bed: Bed, user: ApiUser, role: AdminRole) -> None:
    async with bed.sm() as s:
        await grants.revoke(s, user.id, role, bed.now)
        await s.commit()


async def admin_get(user: ApiUser, path: str) -> Any:
    return await user.get(f"{ADMIN}{path}")


async def admin_post(user: ApiUser, path: str, body: Any = None) -> Any:
    return await user.post(f"{ADMIN}{path}", body)


async def block(user: ApiUser, rec: str | uuid.UUID, kind: str = "recommendation") -> Any:
    return await user.post(
        "/safety/blocks", {"target": {"kind": kind, "id": str(rec)}, "operationId": op()}
    )


async def report(
    user: ApiUser,
    rec: str | uuid.UUID,
    category: str = "harassment",
    *,
    kind: str = "recommendation",
    description: str | None = None,
    operation: str | None = None,
    **extra: Any,
) -> Any:
    body: dict[str, Any] = {
        "target": {"kind": kind, "id": str(rec), **extra},
        "category": category,
        "operationId": operation or op(),
    }
    if description is not None:
        body["description"] = description
    return await user.post("/reports", body)


class Trio:
    """Ana and Ben (an open opportunity) plus Eve, a third person with no part in it."""

    def __init__(self, bed: Bed, ana: ApiUser, ben: ApiUser, eve: ApiUser, opp: Opp) -> None:
        self.bed, self.ana, self.ben, self.eve, self.opp = bed, ana, ben, eve, opp

    @property
    def rec_ana(self) -> str:
        return str(self.opp.rec[self.ana.id])

    @property
    def rec_ben(self) -> str:
        return str(self.opp.rec[self.ben.id])


async def trio(bed: Bed) -> Trio:
    ana, ben, opp = await api_pair(bed)
    eve = await make_api_person(
        bed, "eve@example.com", "Eve", gender="woman", genders=("man",), cupid=True
    )
    return Trio(bed, ana, ben, eve, opp)


async def open_case_about(
    bed: Bed, t: Trio, category: str = "harassment", reporter: ApiUser | None = None
) -> str:
    """Ana (or `reporter`) reports Ben through her recommendation; returns the case id."""
    who = reporter or t.ana
    r = await report(who, t.rec_ana, category)
    assert r.status_code in (200, 201), r.text
    rows = await bed.sql(
        "SELECT id FROM moderation_cases WHERE subject_account_id = :s AND category = :c"
        " ORDER BY created_at DESC LIMIT 1",
        s=t.ben.id,
        c=category,
    )
    return str(rows[0].id)


def blob(doc: Any) -> str:
    return json.dumps(doc, sort_keys=True, default=str)


def at(bed: Bed) -> datetime:
    return bed.now


_ = make_opp_between  # re-exported for ad-hoc tests


async def staff(bed: Bed, name: str, role: AdminRole) -> ApiUser:
    """A real signed-in person with an administrative grant (the CLI path, `grants.grant`)."""
    user = await bed.api_user(f"{name}@example.com", name.capitalize())
    await grant_role(bed, user, role)
    return user


async def case_version(mod: ApiUser, case_id: str) -> int:
    r = await admin_get(mod, f"/cases/{case_id}")
    assert r.status_code == 200, r.text
    return int(r.json()["case"]["version"])


async def act(
    mod: ApiUser, case_id: str, kind: str, reason: str = "harassment", **extra: Any
) -> Any:
    return await admin_post(
        mod,
        f"/cases/{case_id}/actions",
        {
            "kind": kind,
            "reasonCode": reason,
            "expectedVersion": await case_version(mod, case_id),
            "confirm": True,
            "justification": "Justificación interna de prueba",
            **extra,
        },
    )
