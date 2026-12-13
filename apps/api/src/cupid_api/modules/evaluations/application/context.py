"""Collaborators of the evaluations module (held in `app.state.evaluations`)."""

from dataclasses import dataclass
from datetime import datetime

from cupid_api.core.config import Settings
from cupid_api.modules.evaluations.domain.policy import EvaluationsPolicy
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.matchmaking.application.context import MatchmakingContext


@dataclass
class EvaluationsContext:
    """Mutable on purpose: tests swap the policy (the clock is the identity container's)."""

    settings: Settings
    policy: EvaluationsPolicy
    matchmaking: MatchmakingContext
    identity: IdentityContainer | None = None

    def now(self) -> datetime:
        return self.matchmaking.now()
