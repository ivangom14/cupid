"""Collaborators of the matchmaking module (held in `app.state.matchmaking`)."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from cupid_api.core.config import Settings
from cupid_api.core.llm import DisabledGenerator, TextGenerator
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.infrastructure.clock import SystemClock
from cupid_api.modules.matchmaking.application.media import AssignmentMediaSigner
from cupid_api.modules.matchmaking.domain.config import EngineConfig


@dataclass
class ReconcileState:
    """In-memory cursor of the seeding scan over `profiles` (restarts at the beginning)."""

    after: UUID | None = None


@dataclass
class MatchmakingContext:
    """Mutable on purpose: tests swap the config or the clock (through the identity container)."""

    settings: Settings
    config: EngineConfig
    signer: AssignmentMediaSigner
    # The identity container owns THE injectable clock of the API (tests advance it); the CLI has
    # no container and uses the system clock.
    identity: IdentityContainer | None = None
    reconcile: ReconcileState = field(default_factory=ReconcileState)
    # Cupid quips (S1): disabled unless configured; tests swap in a `FakeGenerator`.
    generator: TextGenerator = field(default_factory=DisabledGenerator)

    def now(self) -> datetime:
        return self.identity.clock.now() if self.identity is not None else SystemClock().now()

    @property
    def exclude_synthetic(self) -> bool:
        """Synthetic development accounts never enter the index in production."""
        return self.settings.app_env == "production"
