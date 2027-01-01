"""Account lifecycle hooks other modules subscribe to (Phase 4, contract §3).

Identity never imports other modules: they register listeners in `IdentityContainer.listeners`
at start-up. Listeners run INSIDE the identity transaction, before its commit, so their database
changes commit or roll back together with the account change. They must not commit, must not do
slow I/O (files are cleaned up after the commit by their own module) and must be idempotent.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain.vocabulary import ConsentKind

logger = logging.getLogger("cupid_api.identity")

# Phase 15: «does this module still hold files/rows of a deleted account awaiting deletion?»
CleanupProbe = Callable[[AsyncSession, uuid.UUID], Awaitable[bool]]


class _ProbeRegistry(Protocol):
    cleanup_probes: list[CleanupProbe]


def register_cleanup_probe(registry: _ProbeRegistry, probe: CleanupProbe) -> None:
    """Modules register at start-up (per app instance, through the identity container)."""
    registry.cleanup_probes.append(probe)


async def cleanup_pending(
    probes: Sequence[CleanupProbe], session: AsyncSession, account_id: uuid.UUID
) -> bool:
    """True if any probe reports pending cleanup. A failing probe counts as pending: the person
    is never told that everything was erased when it cannot be checked."""
    for probe in probes:
        try:
            if await probe(session, account_id):
                return True
        except Exception as exc:
            logger.warning("cleanup probe failed", extra={"error_type": type(exc).__name__})
            return True
    return False


class AccountLifecycleListener(Protocol):
    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        """Erase or tombstone the module's data of a deleted account (same transaction)."""

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        """React to a consent being granted or withdrawn (same transaction)."""

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        """Post-commit, best-effort physical cleanup (e.g. files). Never raises.

        Returns True if something is still pending (a later maintenance run will retry), so the
        user is never told that everything was erased while data remains.
        """
