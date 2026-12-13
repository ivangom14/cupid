"""Policy registry (ADR 0017 §8): every activated version is recorded with its SHA-256.

The same version with different content is refused (start-up fails): to change a threshold, change
its `version` too. Reactivating an old version with its original content is fine.
"""

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.modules.evaluations.domain.policy import EvaluationsPolicy, policy_fingerprint
from cupid_api.modules.evaluations.infrastructure.models import AuditModel, PolicyModel


class PolicyConflictError(RuntimeError):
    """A policy version is already recorded with a different content."""


def kind_entries(policy: EvaluationsPolicy) -> list[tuple[str, str, dict[str, Any], str]]:
    """`(kind, version, canonical json, sha256)` of the three parts of the policy."""
    _, whole = policy_fingerprint(policy)
    out: list[tuple[str, str, dict[str, Any], str]] = []
    for kind, version in (
        ("support", policy.support.version),
        ("cycle", policy.cycle.version),
        ("abuse", policy.abuse.version),
    ):
        part = whole[kind]
        canonical = json.dumps(part, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        out.append((kind, version, part, hashlib.sha256(canonical.encode()).hexdigest()))
    return out


async def register_policy(
    sessionmaker: async_sessionmaker[AsyncSession], policy: EvaluationsPolicy, now: datetime
) -> list[str]:
    """Record the active policy. Returns the versions seen for the first time."""
    first: list[str] = []
    async with sessionmaker() as session:
        for kind, version, part, sha in kind_entries(policy):
            inserted = await session.execute(
                pg_insert(PolicyModel)
                .values(
                    version=version,
                    kind=kind,
                    policy=part,
                    sha256=sha,
                    first_activated_at=now,
                    last_activated_at=now,
                )
                .on_conflict_do_nothing()
                .returning(PolicyModel.version)
            )
            if inserted.first() is not None:
                first.append(version)
                session.add(
                    AuditModel(
                        id=uuid.uuid4(),
                        at=now,
                        actor="system",
                        action="policy_activated",
                        detail={"version": version, "kind": kind, "sha256": sha},
                    )
                )
                continue
            stored = await session.scalar(
                sa.select(PolicyModel.sha256).where(PolicyModel.version == version)
            )
            if stored != sha:
                await session.rollback()
                raise PolicyConflictError(
                    f"policy version {version!r} is already recorded with different content;"
                    " change its version to change its values"
                )
            await session.execute(
                sa.update(PolicyModel)
                .where(PolicyModel.version == version)
                .values(last_activated_at=now)
            )
        await session.commit()
    return first
