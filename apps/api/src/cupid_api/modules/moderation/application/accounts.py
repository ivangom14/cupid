"""Administrative account view (`account.view`): reached from a case or by an explicit id; the
state, active restrictions, measures and cases only. No e-mail, birth date, location or photos.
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
from cupid_api.modules.moderation.domain import permissions as perm
from cupid_api.modules.moderation.domain.errors import account_not_found
from cupid_api.modules.moderation.infrastructure.models import ActionModel, CaseModel
from cupid_api.modules.safety.application.restrictions import restrictions_of


@dataclass
class AccountView:
    account_id: uuid.UUID
    status: str
    restrictions: list[tuple[str, datetime, datetime | None]] = field(default_factory=list)
    actions: list[tuple[ActionModel, str]] = field(default_factory=list)
    cases: list[CaseModel] = field(default_factory=list)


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
    view.actions = [(a, effective_status(a, now)) for a in actions]
    stmt = sa.select(CaseModel).where(CaseModel.subject_account_id == account_id)
    if not actor.has(perm.CASE_READ_RESTRICTED):
        stmt = stmt.where(CaseModel.restricted.is_(False))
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
