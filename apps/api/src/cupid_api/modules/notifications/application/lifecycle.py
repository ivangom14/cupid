"""Account deletion: erases everything the module holds about the person, in identity's
transaction."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.notifications.infrastructure.models import (
    DeliveryModel,
    DeviceModel,
    NotificationEventModel,
    NotificationModel,
    PreferenceModel,
)


class NotificationsLifecycle:
    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        for statement in (
            sa.delete(DeliveryModel).where(DeliveryModel.account_id == account_id),
            sa.delete(NotificationEventModel).where(
                NotificationEventModel.recipient_id == account_id
            ),
            sa.delete(NotificationModel).where(NotificationModel.account_id == account_id),
            sa.delete(DeviceModel).where(DeviceModel.account_id == account_id),
            sa.delete(PreferenceModel).where(PreferenceModel.account_id == account_id),
        ):
            await session.execute(statement)

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        return None

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        return False
