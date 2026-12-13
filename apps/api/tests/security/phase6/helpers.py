"""Shared helpers of the Phase 6 security suite."""

import uuid
from typing import Any

from tests.evaluations.helpers import one_pair
from tests.matchmaking.helpers import ApiUser, Bed

__all__ = ["api_cupid", "body", "evaluate", "first_assignment", "one_pair", "problem"]


def body(decision: str = "fit", op: uuid.UUID | None = None, **extra: Any) -> dict[str, Any]:
    return {"decision": decision, "operationId": str(op or uuid.uuid4()), **extra}


async def first_assignment(user: ApiUser, want: int = 1) -> dict[str, Any]:
    r = await user.request(want)
    assert r.status_code == 200 and r.json()["items"], r.text
    item: dict[str, Any] = r.json()["items"][0]
    return item


async def evaluate(user: ApiUser, assignment_id: str, payload: dict[str, Any]) -> Any:
    return await user.post(f"/cupid/assignments/{assignment_id}/evaluation", payload)


async def api_cupid(bed: Bed, n: int = 1) -> list[ApiUser]:
    """`n` real Cupids registered through the public API (token identities)."""
    names = ["Alba", "Berta", "Carla", "Dora", "Elena", "Flor"]
    return [await bed.api_user(f"cupido{i}@example.com", names[i]) for i in range(n)]


def problem(r: Any) -> dict[str, Any]:
    """A problem+json body without the per-request fields."""
    data: dict[str, Any] = dict(r.json())
    for key in ("instance", "requestId", "traceId"):
        data.pop(key, None)
    return data
