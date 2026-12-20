"""Wiring of the moderation module (Phase 8).

`install_moderation` runs AFTER `install_connections`: it builds the module context from
`app.state.safety` / `app.state.photos`, applies the photo publication policy, registers the error
handlers and the account-deletion listener. It adds no background loop: restriction expiry is
evaluated at read time and bookkeeping runs with `make moderation-reconcile`.
"""

from fastapi import FastAPI

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.moderation.application.context import ModerationContext
from cupid_api.modules.moderation.application.lifecycle import ModerationLifecycle
from cupid_api.modules.moderation.presentation.errors import register_moderation_exception_handlers
from cupid_api.modules.photos.application.queries import configure_publication_policy


def install_moderation(app: FastAPI, settings: Settings, identity: IdentityContainer) -> None:
    ctx = ModerationContext(
        settings=settings,
        safety=app.state.safety,
        identity=identity,
        photos=getattr(app.state, "photos", None),
        changes=getattr(app.state, "account_changes", None),
    )
    app.state.moderation = ctx
    configure_publication_policy(settings.photo_publication_policy or "post_review")
    register_moderation_exception_handlers(app)
    identity.listeners.append(ModerationLifecycle())
