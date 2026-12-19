"""Collaborators of the connections module (held in `app.state.connections`)."""

from dataclasses import dataclass
from datetime import datetime

from cupid_api.core.config import Settings
from cupid_api.modules.connections.application.media import ConnectionMediaSigner
from cupid_api.modules.connections.domain.policy import RecommendationPolicy
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.infrastructure.clock import SystemClock
from cupid_api.modules.matchmaking.application.context import MatchmakingContext


@dataclass
class ConnectionsContext:
    """Mutable on purpose: tests swap the policy or advance the clock (identity container)."""

    settings: Settings
    policy: RecommendationPolicy
    matchmaking: MatchmakingContext
    signer: ConnectionMediaSigner
    identity: IdentityContainer | None = None

    def now(self) -> datetime:
        return self.identity.clock.now() if self.identity is not None else SystemClock().now()
