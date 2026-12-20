"""Collaborators of the safety module (held in `app.state.safety`).

`listeners` and `resolvers` are filled at start-up by the modules that react to / resolve safety
targets (connections first, then matchmaking), exactly like identity's lifecycle listeners.
"""

from dataclasses import dataclass, field
from datetime import datetime

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.infrastructure.clock import SystemClock
from cupid_api.modules.safety.application.ports import SafetyListener, TargetResolver
from cupid_api.modules.safety.domain.vocabulary import TargetKind


@dataclass
class SafetyContext:
    settings: Settings
    identity: IdentityContainer | None = None
    listeners: list[SafetyListener] = field(default_factory=list)
    resolvers: dict[TargetKind, TargetResolver] = field(default_factory=dict)

    def now(self) -> datetime:
        return self.identity.clock.now() if self.identity is not None else SystemClock().now()

    def register_resolver(self, resolver: TargetResolver) -> None:
        for kind in resolver.kinds:
            self.resolvers[kind] = resolver
