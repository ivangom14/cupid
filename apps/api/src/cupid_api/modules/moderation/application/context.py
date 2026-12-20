"""Collaborators of the moderation module (held in `app.state.moderation`)."""

from dataclasses import dataclass
from datetime import datetime

from cupid_api.core.account_changes import AccountChangeHub
from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.infrastructure.clock import SystemClock
from cupid_api.modules.photos.application.container import PhotosContainer
from cupid_api.modules.photos.application.ports import ObjectStorage
from cupid_api.modules.safety.application.context import SafetyContext

# Open cases keep their photo evidence held for this long at most; closing a case replaces it by
# the retention period (ADR 0022 §6).
OPEN_CASE_HOLD_DAYS = 730
EVIDENCE_RETENTION_DAYS = 180
AUDIT_RETENTION_DAYS = 730
NOTE_MAX = 2000


@dataclass
class ModerationContext:
    settings: Settings
    safety: SafetyContext
    identity: IdentityContainer | None = None
    photos: PhotosContainer | None = None  # photo files (None in the CLI: holds only)
    changes: AccountChangeHub | None = None

    @property
    def storage(self) -> ObjectStorage | None:
        return self.photos.storage if self.photos is not None else None

    def now(self) -> datetime:
        return self.identity.clock.now() if self.identity is not None else SystemClock().now()
