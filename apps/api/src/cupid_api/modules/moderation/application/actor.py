"""The administrative caller of a request (built by `require_admin` from the database)."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from cupid_api.modules.moderation.domain.errors import (
    action_not_permitted,
    admin_forbidden,
    reauthentication_required,
)


@dataclass(frozen=True)
class AdminActor:
    account_id: uuid.UUID
    roles: frozenset[str]
    permissions: frozenset[str]
    session_started_at: datetime | None
    request_id: str | None = None

    def has(self, permission: str) -> bool:
        return permission in self.permissions

    def require(self, permission: str) -> None:
        if permission not in self.permissions:
            raise admin_forbidden()

    def require_for_action(self, permission: str) -> None:
        """A role that lacks the permission of THIS measure (not of the route)."""
        if permission not in self.permissions:
            raise action_not_permitted()

    def require_recent_login(self, now: datetime, window_minutes: int) -> None:
        started = self.session_started_at
        if started is None or now - started > timedelta(minutes=window_minutes):
            raise reauthentication_required()
