"""Account-deletion listener of the moderation module (ADR 0022 §12). Runs inside identity's
transaction (never commits, no audit lock, idempotent).

Reports MADE by the account lose their reporter (the content stays for the open case); cases and
measures ABOUT it stay for their retention with a `subject_deleted` event; pending appeals close;
administrative roles end with the account. Sessions of a deleted moderator die with the account.
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.domain.vocabulary import ConsentKind
from cupid_api.modules.moderation.application import grants
from cupid_api.modules.moderation.application.appeals import close_open_appeals
from cupid_api.modules.moderation.domain.vocabulary import OPEN_CASE_STATUSES, CaseEventKind
from cupid_api.modules.moderation.infrastructure.models import (
    AdminMfaFactorModel,
    AdminMfaRecoveryCodeModel,
    CaseEventModel,
    CaseModel,
    ReportModel,
)


class ModerationLifecycle:
    async def on_account_deleted(
        self, session: AsyncSession, account_id: uuid.UUID, now: datetime
    ) -> None:
        await session.execute(
            sa.update(ReportModel)
            .where(ReportModel.reporter_id == account_id)
            .values(reporter_id=None)
        )
        open_cases = (
            (
                await session.execute(
                    sa.select(CaseModel.id).where(
                        CaseModel.subject_account_id == account_id,
                        CaseModel.status.in_([s.value for s in OPEN_CASE_STATUSES]),
                    )
                )
            )
            .scalars()
            .all()
        )
        for case_id in open_cases:
            session.add(
                CaseEventModel(
                    case_id=case_id, kind=CaseEventKind.SUBJECT_DELETED.value, occurred_at=now
                )
            )
        await session.execute(
            sa.update(CaseModel).where(CaseModel.assignee_id == account_id).values(assignee_id=None)
        )
        await close_open_appeals(session, account_id, now)
        await grants.revoke_all(session, account_id, now)
        # The account row is a tombstone (no FK cascade): drop the TOTP factor and codes too.
        for model in (AdminMfaRecoveryCodeModel, AdminMfaFactorModel):
            await session.execute(sa.delete(model).where(model.account_id == account_id))

    async def on_consent_changed(
        self,
        session: AsyncSession,
        account_id: uuid.UUID,
        kind: ConsentKind,
        granted: bool,
        now: datetime,
    ) -> None:
        """Moderation depends on no consent."""

    async def after_account_deleted(self, session: AsyncSession, account_id: uuid.UUID) -> bool:
        return False  # no files: photo evidence is held by the photos module
