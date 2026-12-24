"""Collaborators of the reputation module (held in `app.state.reputation`)."""

from dataclasses import dataclass, field
from datetime import datetime

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.infrastructure.clock import SystemClock
from cupid_api.modules.reputation.domain.policy import ReputationPolicy
from cupid_api.modules.reputation.domain.spotlight import RewardsPolicy, load_rewards_policy


@dataclass
class ReputationContext:
    """Mutable on purpose: tests swap the policy or advance the clock (identity container)."""

    settings: Settings
    policy: ReputationPolicy
    identity: IdentityContainer | None = None
    rewards: RewardsPolicy = field(default_factory=load_rewards_policy)

    def now(self) -> datetime:
        return self.identity.clock.now() if self.identity is not None else SystemClock().now()
