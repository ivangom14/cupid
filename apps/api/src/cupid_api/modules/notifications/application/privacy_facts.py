"""The requester's notification settings, devices and notices (Phase 15).

Never push tokens or their hashes, nor notification parameters (they may name other people).
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.privacy_facts import capped
from cupid_api.modules.notifications.infrastructure.models import (
    DeviceModel,
    NotificationModel,
    PreferenceModel,
)


async def export_for(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> dict[str, object]:
    prefs = await session.get(PreferenceModel, account_id)
    d, n = DeviceModel, NotificationModel
    devices, cut_devices = await capped(
        session,
        sa.select(d.platform, d.permission, d.push_enabled, d.created_at, d.last_seen_at)
        .where(d.account_id == account_id)
        .order_by(d.created_at),
    )
    notices, cut_notices = await capped(
        session,
        sa.select(n.kind, n.created_at, n.read_at)
        .where(n.account_id == account_id)
        .order_by(n.created_at, n.id),
    )
    return {
        "preferences": None
        if prefs is None
        else {
            "pushMode": prefs.push_mode,
            "choices": prefs.choices,
            "quietHoursEnabled": prefs.quiet_enabled,
            "quietHoursStart": prefs.quiet_start,
            "quietHoursEnd": prefs.quiet_end,
            "timeZone": prefs.time_zone,
            "pausedUntil": prefs.paused_until,
            "updatedAt": prefs.updated_at,
        },
        "devices": [
            {
                "platform": x.platform,
                "permission": x.permission,
                "pushEnabled": x.push_enabled,
                "createdAt": x.created_at,
                "lastSeenAt": x.last_seen_at,
            }
            for x in devices
        ],
        "notifications": [
            {"type": x.kind, "createdAt": x.created_at, "readAt": x.read_at} for x in notices
        ],
        "truncated": cut_devices or cut_notices,
    }
