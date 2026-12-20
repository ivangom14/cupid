"""Wiring of the chat module (Phase 9).

`install_chat` runs AFTER `install_connections` (it needs `app.state.connections`, the safety
context and identity's listener list) and BEFORE `install_moderation`. It builds the context
(`app.state.chat`), registers the error handlers, the `conversation`/`message` target resolver in
`app.state.safety` and the account-deletion listener.

REAL-TIME HOOK (subagent B): `attach_notifier(app, notifier)` is the ONE place where the
WebSocket hub becomes `ctx.notifier` (the services call it only after a commit and ignore its
failures). B also adds its own lifespan in `main.py`; this module adds no background task.
"""

from fastapi import FastAPI

from cupid_api.core.config import Settings
from cupid_api.modules.chat.application.context import ChatContext
from cupid_api.modules.chat.application.lifecycle import ChatLifecycle
from cupid_api.modules.chat.application.ports import ChatNotifier
from cupid_api.modules.chat.application.safety_hooks import ChatTargetResolver
from cupid_api.modules.chat.presentation.errors import register_chat_exception_handlers
from cupid_api.modules.chat.realtime.install import install_realtime
from cupid_api.modules.identity.application.container import IdentityContainer


def install_chat(app: FastAPI, settings: Settings, identity: IdentityContainer) -> None:
    ctx = ChatContext(settings=settings, connections=app.state.connections, identity=identity)
    app.state.chat = ctx
    register_chat_exception_handlers(app)
    app.state.safety.register_resolver(ChatTargetResolver())
    identity.listeners.append(ChatLifecycle())
    hub = install_realtime(app, identity)  # route, listeners, signal, OpenAPI frames
    attach_notifier(app, hub)


def attach_notifier(app: FastAPI, notifier: ChatNotifier) -> None:
    """Make `notifier` receive every committed message and read update of this app."""
    ctx: ChatContext = app.state.chat
    ctx.notifier = notifier
