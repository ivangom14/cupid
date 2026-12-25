"""Collaborators of the notifications module (held in `app.state.notifications`)."""

from dataclasses import dataclass, field
from datetime import datetime

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.infrastructure.clock import SystemClock
from cupid_api.modules.notifications.application.ports import PushProvider
from cupid_api.modules.notifications.domain.policy import DEFAULT_POLICY, NotificationPolicy


@dataclass
class NotificationsContext:
    """Mutable on purpose: tests swap the policy, the provider or advance the clock."""

    settings: Settings
    provider: PushProvider | None  # None = push disabled (no deliveries are created)
    identity: IdentityContainer | None = None
    policy: NotificationPolicy = field(default_factory=lambda: DEFAULT_POLICY)

    def now(self) -> datetime:
        return self.identity.clock.now() if self.identity is not None else SystemClock().now()
