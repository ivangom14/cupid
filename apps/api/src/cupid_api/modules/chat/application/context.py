"""Collaborators of the chat module (held in `app.state.chat`)."""

from dataclasses import dataclass, field
from datetime import datetime

from cupid_api.core.config import Settings
from cupid_api.modules.chat.application.ports import ChatNotifier, NoopNotifier
from cupid_api.modules.chat.domain.policy import POLICY, ChatPolicy
from cupid_api.modules.connections.application.context import ConnectionsContext
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.infrastructure.clock import SystemClock


@dataclass
class ChatContext:
    """Mutable on purpose: the real-time layer swaps `notifier`; tests swap it or the policy."""

    settings: Settings
    connections: ConnectionsContext
    identity: IdentityContainer | None = None
    policy: ChatPolicy = POLICY
    notifier: ChatNotifier = field(default_factory=NoopNotifier)

    def now(self) -> datetime:
        return self.identity.clock.now() if self.identity is not None else SystemClock().now()
