"""Transactional outbox of the safety module (ids only). Phase 9 chat and Phase 12 notifications
consume it; consumers must be idempotent (ids + `occurred_at`)."""

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.safety.domain.vocabulary import SafetyEventKind
from cupid_api.modules.safety.infrastructure.models import SafetyEventModel


def emit(
    session: AsyncSession,
    kind: SafetyEventKind,
    now: datetime,
    *,
    account_id: uuid.UUID | None = None,
    other_account_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
) -> None:
    session.add(
        SafetyEventModel(
            kind=kind.value,
            account_id=account_id,
            other_account_id=other_account_id,
            subject_id=subject_id,
            occurred_at=now,
        )
    )
