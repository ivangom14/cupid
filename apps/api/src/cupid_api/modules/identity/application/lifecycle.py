"""Account lifecycle hooks other modules subscribe to (Phase 4, contract §3).

Identity never imports other modules: they register listeners in `IdentityContainer.listeners`
at start-up. Listeners run INSIDE the identity transaction, before its commit, so their database
changes commit or roll back together with the account change. They must not commit, must not do
slow I/O (files are cleaned up after the commit by their own module) and must be idempotent.
"""

import uuid
from datetime import datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain.vocabulary import ConsentKind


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
