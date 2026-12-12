"""Collaborators of the photos module (held in `app.state.photos`)."""

from dataclasses import dataclass
from datetime import datetime

from cupid_api.core.account_changes import AccountChangeHub
from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.photos.application.ports import ImageProcessor, ObjectStorage
from cupid_api.modules.photos.application.signing import MediaUrlSigner


@dataclass
class PhotosContainer:
    """Mutable on purpose: tests swap the storage or the processor."""

    settings: Settings
    identity: IdentityContainer
    storage: ObjectStorage
    processor: ImageProcessor
    signer: MediaUrlSigner
    # Phase 5: photo changes are published (before commit) for the matchmaking candidate index.
    changes: AccountChangeHub | None = None

    def now(self) -> datetime:
        # The identity clock is the single injectable clock of the API (tests advance it).
        return self.identity.clock.now()
