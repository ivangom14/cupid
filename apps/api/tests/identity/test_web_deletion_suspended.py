"""Phase 15: deleting a suspended account on the web still leaves the evasion guard (B-01)."""

import uuid

from sqlalchemy import text

from cupid_api.modules.safety.domain.vocabulary import RestrictionKind
from tests.matchmaking.conftest import bed, make_bed  # noqa: F401
from tests.matchmaking.helpers import Bed
from tests.safety.helpers import restrict

W = "/api/v1/account-deletion"
EMAIL = "suspendida@example.com"


async def test_suspended_account_deleted_on_the_web_cannot_sign_up_again(
    bed: Bed,  # noqa: F811
) -> None:
    result = await bed.h.ready_user(EMAIL)
    account = uuid.UUID(result["account"]["id"])
    await restrict(bed, account, RestrictionKind.SUSPENSION, hours=72)
    bed.h.mail.clear()
    assert (await bed.h.post(f"{W}/requests", {"email": EMAIL})).status_code == 202
    code = bed.h.mails_to(EMAIL)[-1].body.split(": ")[1][:6]
    done = await bed.h.post(f"{W}/confirm", {"email": EMAIL, "code": code, "confirm": True})
    assert done.status_code == 200, done.text
    async with bed.h.app.state.sessionmaker() as s:
        guards = (await s.execute(text("SELECT count(*) FROM evasion_guards"))).scalar_one()
    assert guards == 1
    bed.h.mail.clear()
    assert (await bed.h.register(EMAIL)).status_code == 202
    assert bed.h.mails_to(EMAIL) == []
