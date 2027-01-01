"""Administrative account view (`account.view`): reached from a case or by an explicit id; the
state, active restrictions, measures, cases and counts of reports and blocks only. No e-mail,
birth date, location, photos or other people.
Every consultation is audited."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.facts import account_facts
from cupid_api.modules.moderation.application import audit
from cupid_api.modules.moderation.application.actions import effective_status
from cupid_api.modules.moderation.application.actor import AdminActor
from cupid_api.modules.moderation.application.cases import case_visibility
from cupid_api.modules.moderation.domain import permissions as perm
from cupid_api.modules.moderation.domain.categories import RESTRICTED_CATEGORIES
from cupid_api.modules.moderation.domain.errors import account_not_found
from cupid_api.modules.moderation.infrastructure.models import (
    ActionModel,
    CaseModel,
    ReportModel,
)
from cupid_api.modules.safety.application.moderation_facts import block_counts
from cupid_api.modules.safety.application.restrictions import restrictions_of


@dataclass
class AccountView:
    account_id: uuid.UUID
    status: str
    restrictions: list[tuple[str, datetime, datetime | None]] = field(default_factory=list)
    actions: list[tuple[ActionModel, str]] = field(default_factory=list)
    cases: list[CaseModel] = field(default_factory=list)
    reports_received: dict[str, int] = field(default_factory=dict)  # category -> count
    reports_made: int = 0
    blocks_made: int = 0
    blocks_received: int = 0
    hidden_justifications: set[uuid.UUID] = field(default_factory=set)  # action ids


async def account_view(
    session: AsyncSession, actor: AdminActor, account_id: uuid.UUID, now: datetime
) -> AccountView:
    actor.require(perm.ACCOUNT_VIEW)
    facts = await account_facts(session, account_id)
    if facts is None or account_id == actor.account_id:  # never one's own record (D-01)
        raise account_not_found()
    view = AccountView(account_id=account_id, status=facts.status.value)
    view.restrictions = [
        (r.kind, r.starts_at, r.ends_at) for r in await restrictions_of(session, account_id, now)
    ]
    actions = (
        (
            await session.execute(
                sa.select(ActionModel)
                .where(ActionModel.account_id == account_id)
                .order_by(ActionModel.created_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    # Measures whose reason is a restricted category (CSAE, NCII, minors) are not listed to
    # staff without `case.read_restricted` (security review, Phase 15): the category and the
    # photo id would reveal the restricted case. Active restrictions still show above.
    if not actor.has(perm.CASE_READ_RESTRICTED):
        restricted = {c.value for c in RESTRICTED_CATEGORIES}
        actions = [a for a in actions if a.reason_code not in restricted]
    view.actions = [(a, effective_status(a, now)) for a in actions]
    # The same visibility as the queue (restricted and conflict of interest).
    visible = case_visibility(actor)
    case_ids = [a.case_id for a in actions if a.case_id is not None]
    if case_ids:
        readable = set(
            (
                await session.scalars(
                    sa.select(CaseModel.id).where(CaseModel.id.in_(case_ids), *visible)
                )
            ).all()
        )
        view.hidden_justifications = {
            a.id for a in actions if a.case_id is not None and a.case_id not in readable
        }
    stmt = sa.select(CaseModel).where(CaseModel.subject_account_id == account_id, *visible)
    received = (
        sa.select(ReportModel.category, sa.func.count())
        .join(CaseModel, CaseModel.id == ReportModel.case_id)
        .where(ReportModel.reported_account_id == account_id, *visible)
        .group_by(ReportModel.category)
    )
    if not actor.has(perm.CASE_READ_RESTRICTED):
        received = received.where(
            ReportModel.category.not_in([c.value for c in RESTRICTED_CATEGORIES])
        )
    view.reports_received = {k: int(v) for k, v in (await session.execute(received)).all()}
    view.reports_made = int(
        await session.scalar(
            sa.select(sa.func.count()).where(ReportModel.reporter_id == account_id)
        )
        or 0
    )
    blocks = await block_counts(session, account_id)
    view.blocks_made, view.blocks_received = blocks.made, blocks.received
    view.cases = list(
        (await session.execute(stmt.order_by(CaseModel.created_at.desc()).limit(50)))
        .scalars()
        .all()
    )
    await audit.append(
        session,
        now=now,
        action="account.viewed",
        resource_kind="account",
        resource_id=account_id,
        actor_kind="moderator",
        actor_id=actor.account_id,
        correlation_id=actor.request_id,
    )
    return view
