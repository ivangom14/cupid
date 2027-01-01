"""Content that is never served to the panel (ADR 0035): the photo or message of a report of
child sexual exploitation is not shown to anyone, supervisors included. The evidence stays held
for the legal procedure; measures (content removal, suspension) do not need to view it."""

import uuid

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.moderation.domain.categories import RESTRICTED_CATEGORIES
from cupid_api.modules.moderation.domain.vocabulary import EvidenceKind, ReportCategory
from cupid_api.modules.moderation.infrastructure.models import CaseModel, EvidenceModel, ReportModel

_CSAE = ReportCategory.CHILD_SEXUAL_EXPLOITATION.value
_CONTENT_KINDS = (EvidenceKind.PHOTO_REFERENCE.value, EvidenceKind.MESSAGE_SNAPSHOT.value)


async def case_withheld(session: AsyncSession, case_id: uuid.UUID) -> bool:
    """The case, or any report attached to it, is about child sexual exploitation."""
    by_case = sa.select(CaseModel.id).where(CaseModel.id == case_id, CaseModel.category == _CSAE)
    by_report = sa.select(ReportModel.id).where(
        ReportModel.case_id == case_id, ReportModel.category == _CSAE
    )
    return bool(await session.scalar(sa.select(sa.or_(by_case.exists(), by_report.exists()))))


async def photo_withheld(session: AsyncSession, photo_id: uuid.UUID) -> bool:
    """Reported as such anywhere, or evidence of such a case."""
    reported = sa.select(ReportModel.id).where(
        ReportModel.resource_ref == photo_id, ReportModel.category == _CSAE
    )
    held = (
        sa.select(EvidenceModel.id)
        .join(CaseModel, CaseModel.id == EvidenceModel.case_id)
        .where(EvidenceModel.photo_id == photo_id, CaseModel.category == _CSAE)
    )
    return bool(await session.scalar(sa.select(sa.or_(reported.exists(), held.exists()))))


async def _message_withheld(session: AsyncSession, message_id: str) -> bool:
    """The same message may be the snapshot of another case: withheld there too."""
    stmt = (
        sa.select(EvidenceModel.id)
        .join(ReportModel, ReportModel.id == EvidenceModel.report_id)
        .where(
            EvidenceModel.kind == EvidenceKind.MESSAGE_SNAPSHOT.value,
            EvidenceModel.content["messageId"].astext == message_id,
            ReportModel.category == _CSAE,
        )
    )
    return bool(await session.scalar(sa.select(stmt.exists())))


async def evidence_withheld(session: AsyncSession, row: EvidenceModel) -> bool:
    if row.kind not in _CONTENT_KINDS:
        return False
    if await case_withheld(session, row.case_id):
        return True
    if row.photo_id is not None:
        return await photo_withheld(session, row.photo_id)
    message_id = row.content.get("messageId")
    return message_id is not None and await _message_withheld(session, str(message_id))


async def photo_restricted(session: AsyncSession, photo_id: uuid.UUID) -> bool:
    """The photo was reported under a restricted category (only supervisors may review it)."""
    stmt = sa.select(ReportModel.id).where(
        ReportModel.resource_ref == photo_id,
        ReportModel.category.in_([c.value for c in RESTRICTED_CATEGORIES]),
    )
    return bool(await session.scalar(sa.select(stmt.exists())))
