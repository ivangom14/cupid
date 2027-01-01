"""Assembles the export (`export-1`) from every module's `privacy_facts`. Never logged."""

import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.chat.application import privacy_facts as chat
from cupid_api.modules.connections.application import privacy_facts as connections
from cupid_api.modules.evaluations.application import privacy_facts as evaluations
from cupid_api.modules.identity.application import privacy_facts as identity
from cupid_api.modules.matchmaking.application import privacy_facts as matchmaking
from cupid_api.modules.moderation.application import privacy_facts as moderation
from cupid_api.modules.notifications.application import privacy_facts as notifications
from cupid_api.modules.photos.application import privacy_facts as photos
from cupid_api.modules.profiles.application import privacy_facts as profiles
from cupid_api.modules.reputation.application import privacy_facts as reputation
from cupid_api.modules.safety.application import privacy_facts as safety

FORMAT_VERSION = "export-1"

Exporter = Callable[[AsyncSession, uuid.UUID, datetime], Awaitable[dict[str, object]]]

SECTIONS: dict[str, Exporter] = {
    "identity": identity.export_for,
    "profiles": profiles.export_for,
    "photos": photos.export_for,
    "matchmaking": matchmaking.export_for,
    "evaluations": evaluations.export_for,
    "connections": connections.export_for,
    "chat": chat.export_for,
    "safety": safety.export_for,
    "moderation": moderation.export_for,
    "reputation": reputation.export_for,
    "notifications": notifications.export_for,
}


async def build_sections(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, dict[str, object]]:
    return {name: await export(session, account_id, now) for name, export in SECTIONS.items()}
