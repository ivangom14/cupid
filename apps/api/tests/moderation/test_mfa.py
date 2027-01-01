"""Administrative TOTP (ADR 0034): CLI enrolment, verification, replay, lockout, recovery codes,
the gate of `require_admin` and what is stored."""

import asyncio
import base64
import json
import re
import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest

from cupid_api.core.config import get_settings
from cupid_api.modules.moderation import cli
from cupid_api.modules.moderation.application import mfa
from cupid_api.modules.moderation.domain.vocabulary import AdminRole
from tests.identity.conftest import TEST_DB
from tests.moderation.conftest import A, User, World, sql


def enforce(world: World) -> None:
    world.h.app.state.moderation.settings.admin_mfa_enforced_envs = ["test"]


async def enrol(world: World, user: User) -> mfa.Enrolment:
    async with world.h.app.state.sessionmaker() as s:
        result = await mfa.enroll(
            s, world.h.app.state.moderation.settings, user.id, world.h.clock.now()
        )
        await s.commit()
    return result


def code_at(world: World, secret_base32: str, offset_steps: int = 0) -> str:
    secret = base64.b32decode(secret_base32 + "=" * (-len(secret_base32) % 8))
    ts = int(world.h.clock.now().timestamp()) + 30 * offset_steps
    return mfa.totp_for(secret).generate(ts).decode()


def wrong_code(world: World, secret_base32: str) -> str:
    valid = {code_at(world, secret_base32, i) for i in (-1, 0, 1)}
    return next(c for c in ("000000", "111111", "222222", "333333") if c not in valid)


async def verify(user: User, code: str, path: str = "verify") -> Any:
    return await user.post(f"{A}/mfa/{path}", {"code": code})


async def audit_actions(world: World) -> list[str]:
    return [r.action for r in await sql(world, "SELECT action FROM moderation_audit_log")]


async def test_enforced_environment_needs_enrolment_then_elevation(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    enforce(world)
    r = await mod.get(f"{A}/cases")
    assert r.status_code == 403 and r.json()["code"] == "admin_mfa_not_enrolled"
    assert (await mod.get(f"{A}/mfa/status")).json() == {
        "enrolled": False,
        "active": False,
        "elevated": False,
        "elevatedUntil": None,
    }
    r = await verify(mod, "123456")
    assert r.status_code == 403 and r.json()["code"] == "admin_mfa_not_enrolled"

    enrolment = await enrol(world, mod)
    r = await mod.get(f"{A}/cases")
    assert r.status_code == 403 and r.json()["code"] == "admin_mfa_required"
    r = await verify(mod, code_at(world, enrolment.secret_base32))
    assert r.status_code == 200, r.text
    assert r.json()["active"] is True and r.json()["elevated"] is True
    assert (await mod.get(f"{A}/cases")).status_code == 200
    assert "mfa_verified" in await audit_actions(world)

    # the elevation belongs to ONE sign-in session
    other = (await world.h.login(mod.email)).json()["tokens"]["accessToken"]
    r = await world.h.get(f"{A}/cases", token=other)
    assert r.status_code == 403 and r.json()["code"] == "admin_mfa_required"

    # and expires
    await sql(
        world,
        "UPDATE admin_mfa_sessions SET verified_at = :t",
        t=world.h.clock.now() - timedelta(hours=13),
    )
    r = await mod.get(f"{A}/cases")
    assert r.status_code == 403 and r.json()["code"] == "admin_mfa_required"


async def test_an_active_factor_is_required_even_where_not_enforced(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    enrolment = await enrol(world, mod)
    assert (await mod.get(f"{A}/cases")).status_code == 200  # pending: not enforced yet
    assert (await verify(mod, code_at(world, enrolment.secret_base32))).status_code == 200
    other = (await world.h.login(mod.email)).json()["tokens"]["accessToken"]
    r = await world.h.get(f"{A}/cases", token=other)
    assert r.status_code == 403 and r.json()["code"] == "admin_mfa_required"


async def test_a_code_cannot_be_replayed_and_neighbouring_steps_are_accepted(
    world: World,
) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    enrolment = await enrol(world, mod)
    first = code_at(world, enrolment.secret_base32, -1)  # clock skew of one step
    assert (await verify(mod, first)).status_code == 200
    r = await verify(mod, first)
    assert r.status_code == 403 and r.json()["code"] == "invalid_code"
    assert (await verify(mod, code_at(world, enrolment.secret_base32))).status_code == 200
    r = await verify(mod, code_at(world, enrolment.secret_base32, 2))  # outside the window
    assert r.status_code == 403


async def test_five_failures_lock_the_factor_for_15_minutes(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    enrolment = await enrol(world, mod)
    for _ in range(4):
        r = await verify(mod, wrong_code(world, enrolment.secret_base32))
        assert r.status_code == 403 and r.json()["code"] == "invalid_code"
    r = await verify(mod, wrong_code(world, enrolment.secret_base32))
    assert r.status_code == 429 and r.json()["code"] == "mfa_locked"
    r = await verify(mod, code_at(world, enrolment.secret_base32))  # even the right code
    assert r.status_code == 429
    actions = await audit_actions(world)
    assert actions.count("mfa_failed") == 4 and "mfa_locked" in actions
    world.h.clock.advance(minutes=16)
    assert (await verify(mod, code_at(world, enrolment.secret_base32))).status_code == 200


async def test_repeated_locks_within_a_day_escalate(world: World) -> None:
    """Second security review (Phase 15): 15 min, then 30 min, then 60 min... (cap 24 h)."""
    from cupid_api.modules.moderation.domain.mfa import lock_duration

    assert [lock_duration(n).total_seconds() / 60 for n in range(4)] == [15, 30, 60, 120]
    assert lock_duration(50).total_seconds() == 24 * 3600
    mod = await world.staff("mod", AdminRole.MODERATOR)
    enrolment = await enrol(world, mod)
    for expected_minutes in (15, 30, 60):
        for _ in range(5):
            r = await verify(mod, wrong_code(world, enrolment.secret_base32))
        assert r.status_code == 429
        rows = await sql(world, "SELECT locked_until FROM admin_mfa_factors")
        remaining = rows[0].locked_until - world.h.clock.now()
        assert remaining.total_seconds() == expected_minutes * 60
        world.h.clock.advance(minutes=expected_minutes + 1)
    # (Unlocking after the lock is covered by test_five_failures_lock_the_factor_for_15_minutes;
    # by now the access token of this test has expired.)


async def test_success_resets_the_failure_counter(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    enrolment = await enrol(world, mod)
    for _ in range(4):
        await verify(mod, wrong_code(world, enrolment.secret_base32))
    assert (await verify(mod, code_at(world, enrolment.secret_base32))).status_code == 200
    rows = await sql(world, "SELECT failed_attempts FROM admin_mfa_factors")
    assert rows[0].failed_attempts == 0


async def test_recovery_codes_work_once_and_only_for_an_active_factor(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    enrolment = await enrol(world, mod)
    assert len(enrolment.recovery_codes) == 10
    assert re.fullmatch(r"([A-Z2-7]{4}-){3}[A-Z2-7]{4}", enrolment.recovery_codes[0])
    r = await verify(mod, enrolment.recovery_codes[0], "recovery")  # still pending
    assert r.status_code == 403
    await verify(mod, code_at(world, enrolment.secret_base32))
    enforce(world)
    token = (await world.h.login(mod.email)).json()["tokens"]["accessToken"]
    typed = enrolment.recovery_codes[1].replace("-", " ").lower()
    r = await world.h.post(f"{A}/mfa/recovery", {"code": typed}, token=token)
    assert r.status_code == 200, r.text
    assert (await world.h.get(f"{A}/cases", token=token)).status_code == 200
    r = await world.h.post(f"{A}/mfa/recovery", {"code": typed}, token=token)
    assert r.status_code == 403 and r.json()["code"] == "invalid_code"
    assert "mfa_recovery_used" in await audit_actions(world)


async def test_nothing_secret_is_stored_in_clear_or_audited(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    enrolment = await enrol(world, mod)
    secret = base64.b32decode(enrolment.secret_base32)
    factor = (await sql(world, "SELECT secret_ciphertext, key_version FROM admin_mfa_factors"))[0]
    assert len(secret) == 20 and secret not in factor.secret_ciphertext
    assert len(factor.secret_ciphertext) == 12 + 20 + 16  # nonce, ciphertext, GCM tag
    hashes = [
        r.code_hash for r in await sql(world, "SELECT code_hash FROM admin_mfa_recovery_codes")
    ]
    for code in enrolment.recovery_codes:
        assert all(code.replace("-", "").encode() not in h for h in hashes)
    await verify(mod, code_at(world, enrolment.secret_base32))
    log = await sql(world, "SELECT * FROM moderation_audit_log")
    text = json.dumps([dict(r._mapping) for r in log], default=str)
    assert enrolment.secret_base32 not in text and "otpauth" not in text
    assert enrolment.recovery_codes[0] not in text
    assert "cupii-admin-" in enrolment.uri and "%40" not in enrolment.uri
    assert mod.email not in enrolment.uri


async def test_a_missing_key_version_fails_closed(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    enrolment = await enrol(world, mod)
    await sql(world, "UPDATE admin_mfa_factors SET key_version = 'gone'")
    r = await verify(mod, code_at(world, enrolment.secret_base32))
    assert r.status_code == 503 and r.json()["code"] == "admin_mfa_unavailable"


async def test_only_role_holders_reach_the_mfa_routes(world: World) -> None:
    ana = await world.user("ana")
    for r in (
        await ana.get(f"{A}/mfa/status"),
        await verify(ana, "123456"),
        await verify(ana, "x", "recovery"),
    ):
        assert r.status_code == 403 and r.json()["code"] == "admin_forbidden"
    enforce(world)
    r = await ana.get(f"{A}/cases")
    assert r.status_code == 403 and r.json()["code"] == "admin_forbidden"
    assert (await world.h.get(f"{A}/mfa/status")).status_code == 401
    with pytest.raises(ValueError, match="administrative role"):
        await enrol(world, ana)


async def test_revoking_a_role_drops_the_elevation(world: World) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    await world.grant(mod, AdminRole.SUPERVISOR)
    enrolment = await enrol(world, mod)
    await verify(mod, code_at(world, enrolment.secret_base32))
    await world.revoke(mod, AdminRole.SUPERVISOR)  # still a moderator
    assert await sql(world, "SELECT 1 FROM admin_mfa_sessions") == []
    r = await mod.get(f"{A}/cases")
    assert r.status_code == 403 and r.json()["code"] == "admin_mfa_required"


async def test_high_impact_needs_recent_sign_in_and_elevation(world: World) -> None:
    from tests.moderation.conftest import make_case

    case = await make_case(world)
    sup = await world.staff("sup", AdminRole.SUPERVISOR)
    enrolment = await enrol(world, sup)
    await verify(sup, code_at(world, enrolment.secret_base32))
    world.h.clock.advance(minutes=16)
    r = await case.act(who=sup, kind="suspension_indefinite")
    assert r.status_code == 403 and r.json()["code"] == "reauthentication_required"


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("DATABASE_URL", TEST_DB)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def test_cli_enrol_status_and_reset(
    world: World, cli_env: None, capsys: pytest.CaptureFixture[str]
) -> None:
    mod = await world.staff("mod", AdminRole.MODERATOR)
    account = str(mod.id)
    run = asyncio.to_thread
    assert await run(cli.main, ["mfa-enroll", "--account", account]) == 0
    out = capsys.readouterr().out
    assert "otpauth://totp/" in out and "issuer=cupii" in out
    assert len(re.findall(r"^  [A-Z2-7-]{19}$", out, re.MULTILINE)) == 10
    assert await run(cli.main, ["mfa-status", "--account", account]) == 0
    out = capsys.readouterr().out
    assert '"enrolled": true' in out and '"active": false' in out and "secret" not in out
    assert await run(cli.main, ["mfa-reset", "--account", account]) == 2  # needs --confirm
    assert await run(cli.main, ["mfa-reset", "--account", account, "--confirm"]) == 0
    assert await sql(world, "SELECT 1 FROM admin_mfa_factors") == []
    assert await sql(world, "SELECT 1 FROM admin_mfa_recovery_codes") == []
    assert await run(cli.main, ["mfa-enroll", "--account", str(uuid.uuid4())]) == 2
    rows = await sql(world, "SELECT action, actor_kind FROM moderation_audit_log")
    cli_actions = {r.action for r in rows if r.actor_kind == "cli"}
    assert {"mfa_enrolled", "mfa_reset", "mfa_status_read"} <= cli_actions


async def test_account_deletion_removes_the_factor_and_recovery_codes(world: World) -> None:
    """The account row is a tombstone (no FK cascade): the lifecycle deletes the TOTP data."""
    user = await world.staff("mfa-del", AdminRole.MODERATOR)
    await enrol(world, user)
    assert await sql(world, "SELECT 1 FROM admin_mfa_factors") != []
    r = await world.h.post(
        "/api/v1/account/deletion",
        {"password": "horse-staple-lantern-42", "confirm": "DELETE"},
        token=user.token,
    )
    assert r.status_code in (200, 202, 204), r.text
    assert await sql(world, "SELECT 1 FROM admin_mfa_factors") == []
    assert await sql(world, "SELECT 1 FROM admin_mfa_recovery_codes") == []
