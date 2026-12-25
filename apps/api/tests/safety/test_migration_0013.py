"""Phase 13: migration 0013 is reversible and touches no existing data (real PostgreSQL)."""

import asyncio

from alembic import command
from alembic.config import Config

from tests.identity.conftest import API_ROOT, TEST_DB
from tests.matchmaking.helpers import Bed
from tests.safety.test_evasion_guard import suspended_and_deleted


def _cfg() -> Config:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.attributes["url"] = TEST_DB
    return cfg


async def tables(bed: Bed) -> set[str]:
    rows = await bed.sql(
        "SELECT tablename FROM pg_tables WHERE tablename LIKE 'evasion_%'"
        " UNION SELECT indexname FROM pg_indexes"
        " WHERE indexname = 'ix_notification_deliveries_processing'"
    )
    return {r[0] for r in rows}


async def test_downgrade_drops_only_what_0013_adds_and_upgrade_restores_it(bed: Bed) -> None:
    account, restriction = await suspended_and_deleted(bed)
    before = await bed.sql(
        "SELECT (SELECT count(*) FROM accounts), (SELECT count(*) FROM account_restrictions),"
        " (SELECT count(*) FROM security_events)"
    )
    assert await tables(bed) == {
        "evasion_guards",
        "evasion_key_versions",
        "ix_notification_deliveries_processing",
    }
    await asyncio.to_thread(command.downgrade, _cfg(), "0012")
    try:
        assert await tables(bed) == set()
        after = await bed.sql(
            "SELECT (SELECT count(*) FROM accounts), (SELECT count(*) FROM account_restrictions),"
            " (SELECT count(*) FROM security_events)"
        )
        assert after == before  # existing data untouched
        assert (
            await bed.scalar("SELECT status FROM account_restrictions WHERE id = :r", r=restriction)
            == "active"
        )
    finally:
        await asyncio.to_thread(command.upgrade, _cfg(), "head")
    assert len(await tables(bed)) == 3
    assert await bed.scalar("SELECT count(*) FROM evasion_guards") == 0  # downgrade lost them
    assert account
