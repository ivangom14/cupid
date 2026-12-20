"""Central authorisation of a connection (ADR 0020 §6). OWNER: subagent B.

`authorize_match` is THE point the Phase 9 chat (and any future surface) must go through: the caller
is a member (otherwise the same 404 as an unknown id), and the state is computed LIVE: `active`
status AND both accounts active AND `can_connect` (Phase 8 hooks in `safety`). A disabled account
does not change the row: the connection simply becomes unreachable until the account returns.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.connections.application.errors import match_not_found
from cupid_api.modules.connections.application.safety import ConnectVerdict, connect_verdicts
from cupid_api.modules.connections.application.views import AuthorizedMatch
from cupid_api.modules.connections.domain.rules import MatchStatus
from cupid_api.modules.connections.infrastructure.models import MatchModel
from cupid_api.modules.safety.application.policy import safety_of
from cupid_api.modules.safety.domain.vocabulary import Capability, InteractionContext


def is_member(match: MatchModel, account_id: uuid.UUID) -> bool:
    return account_id in (match.account_low, match.account_high)


def other_of(match: MatchModel, account_id: uuid.UUID) -> uuid.UUID:
    return match.account_high if match.account_low == account_id else match.account_low


def public_status(stored: str, accessible: bool, *, restricted: bool = False) -> str:
    """`active` | `ended` | `restricted` | `unavailable`.

    `restricted` (Phase 8) is shown ONLY to the person who is under a `contact` measure; to the
    other person the connection simply looks `unavailable`, like a deleted or disabled account."""
    if stored == MatchStatus.ENDED.value:
        return "ended"
    if stored == MatchStatus.ACTIVE.value and accessible:
        return "active"
    if stored == MatchStatus.ACTIVE.value and restricted:
        return "restricted"
    return "unavailable"


async def authorize_matches(
    session: AsyncSession,
    account_id: uuid.UUID,
    matches: Sequence[MatchModel],
    now: datetime | None = None,
) -> list[AuthorizedMatch]:
    """Live verdict of several matches the caller belongs to (a fixed number of queries, no
    N+1). A block ends the match for good (the listener); a `contact` restriction or a suspension
    of EITHER person makes it `restricted`/`unavailable` without ending it, and it comes back
    when the measure is lifted or expires."""
    moment = now if now is not None else datetime.now(UTC)
    verdicts = await connect_verdicts(
        session,
        [(m.account_low, m.account_high) for m in matches],
        moment,
        (InteractionContext.MATCH,),
    )
    own_restricted = False
    if any(v is ConnectVerdict.RESTRICTED for v in verdicts.values()):
        own_restricted = not (await safety_of(session, account_id, moment)).allows(
            Capability.CONTACT
        )
    out: list[AuthorizedMatch] = []
    for m in matches:
        verdict = verdicts[(m.account_low, m.account_high)]
        accessible = m.status == MatchStatus.ACTIVE.value and verdict is ConnectVerdict.OK
        celebrated = m.low_celebrated_at if m.account_low == account_id else m.high_celebrated_at
        status = public_status(
            m.status,
            accessible,
            restricted=verdict is ConnectVerdict.RESTRICTED and own_restricted,
        )
        out.append(
            AuthorizedMatch(
                match=m,
                other_id=other_of(m, account_id),
                accessible=accessible,
                public_status=status,
                celebrate=status == "active" and celebrated is None,
            )
        )
    return out


async def authorize_match(
    session: AsyncSession, account_id: uuid.UUID, match_id: uuid.UUID, now: datetime
) -> AuthorizedMatch:
    """Member or 404; live accessibility. Never changes anything."""
    match = await session.scalar(
        sa.select(MatchModel)
        .where(
            MatchModel.id == match_id,
            sa.or_(MatchModel.account_low == account_id, MatchModel.account_high == account_id),
        )
        .execution_options(populate_existing=True)
    )
    if match is None:
        raise match_not_found()
    return (await authorize_matches(session, account_id, [match], now))[0]
