"""Pure rules of the reward catalog `rewards-1` and the spotlight policy `rwd-1` (ADR 0026)."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from cupid_api.modules.reputation.domain import rewards as r
from cupid_api.modules.reputation.domain import spotlight as sp
from cupid_api.modules.reputation.domain.vocabulary import LevelId

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
NONE: frozenset[str] = frozenset()


def _due(level: LevelId, badges: frozenset[str] = NONE, existing=frozenset(), **kw):  # type: ignore[no-untyped-def]
    args = {"frozen": False, "in_fraud_cooldown": False, **kw}
    return r.grants_due(level=level, badges=badges, existing=existing, now=NOW, **args)


def test_catalog_is_small_valid_and_stable() -> None:
    r.validate_catalog()
    assert [x.id for x in r.CATALOG] == [
        "featured_frame",
        "trusted_seal",
        "level_spotlight",
        "rising_spotlight",
        "sustained_quality",
    ]
    assert r.CATALOG_VERSION == "rewards-1"
    assert {x.category for x in r.CATALOG} == set(r.RewardCategory)


def test_catalog_rejects_duplicates_and_inconsistent_kinds() -> None:
    with pytest.raises(ValueError):
        r.validate_catalog((r.CATALOG[0], r.CATALOG[0]))
    with pytest.raises(ValueError):
        r.validate_catalog((replace(r.CATALOG[2], duration_days=None),))
    with pytest.raises(ValueError):
        r.validate_catalog((replace(r.CATALOG[0], duration_days=30),))
    unknown = r.RewardRequirement(r.RequirementKind.BADGE, badge="nope")
    with pytest.raises(ValueError):
        r.validate_catalog((replace(r.CATALOG[4], requires=(unknown,)),))


def test_new_cupid_unlocks_nothing() -> None:
    assert _due(LevelId.NEW) == []
    assert _due(LevelId.APPRENTICE) == []


def test_reaching_notable_unlocks_frame_and_one_spotlight_window() -> None:
    plans = {(p.reward_id, p.occurrence): p for p in _due(LevelId.NOTABLE)}
    assert set(plans) == {("featured_frame", "once"), ("level_spotlight", "level-3")}
    window = plans[("level_spotlight", "level-3")]
    assert window.starts_at == NOW and window.ends_at == NOW + timedelta(days=30)
    assert plans[("featured_frame", "once")].ends_at is None


def test_grants_are_idempotent_and_revoked_ones_never_come_back() -> None:
    existing = frozenset({("featured_frame", "once"), ("level_spotlight", "level-3")})
    assert _due(LevelId.NOTABLE, existing=existing) == []


def test_jumping_levels_gives_one_window_and_oscillation_gives_none() -> None:
    plans = _due(LevelId.TRUSTED)
    windows = [p.occurrence for p in plans if p.reward_id == "level_spotlight"]
    assert windows == ["level-5"]
    assert ("trusted_seal", "once") in {(p.reward_id, p.occurrence) for p in plans}
    # Demoted to 4 and promoted again to 5: level-5 already exists -> nothing new.
    existing = frozenset((p.reward_id, p.occurrence) for p in plans)
    assert _due(LevelId.TRUSTED, existing=existing) == []
    # A genuinely new level gives a new window.
    assert [p.occurrence for p in _due(LevelId.REFERENCE, existing=existing)] == ["level-6"]


def test_frozen_or_fraud_cooldown_grants_nothing() -> None:
    assert _due(LevelId.REFERENCE, frozen=True) == []
    assert _due(LevelId.REFERENCE, in_fraud_cooldown=True) == []


def test_rising_spotlight_only_for_newcomers_with_good_eye() -> None:
    eye = frozenset({"good_eye"})
    assert ("rising_spotlight", "once") in {
        (p.reward_id, p.occurrence) for p in _due(LevelId.APPRENTICE, eye)
    }
    assert "rising_spotlight" not in {p.reward_id for p in _due(LevelId.EXPERT, eye)}
    assert "rising_spotlight" not in {p.reward_id for p in _due(LevelId.APPRENTICE)}


def test_sustained_quality_needs_both_badges() -> None:
    assert "sustained_quality" not in {
        p.reward_id for p in _due(LevelId.NOTABLE, frozenset({"trajectory"}))
    }
    both = frozenset({"trajectory", "sharp"})
    assert "sustained_quality" in {p.reward_id for p in _due(LevelId.NOTABLE, both)}


def test_badge_revoked_for_fraud_revokes_dependent_rewards_only() -> None:
    grants = [
        r.ExistingGrant("rising_spotlight", "once", revoked=False),
        r.ExistingGrant("sustained_quality", "once", revoked=False),
        r.ExistingGrant("featured_frame", "once", revoked=False),
        r.ExistingGrant("level_spotlight", "level-3", revoked=False),
    ]
    out = r.revocations_due(revoked_badges=frozenset({"good_eye"}), grants=grants)
    assert [g.reward_id for g in out] == ["rising_spotlight"]
    out = r.revocations_due(revoked_badges=frozenset({"sharp"}), grants=grants)
    assert [g.reward_id for g in out] == ["sustained_quality"]
    already = [r.ExistingGrant("rising_spotlight", "once", revoked=True)]
    assert r.revocations_due(revoked_badges=frozenset({"good_eye"}), grants=already) == []


def _state(reward_id: str, **kw):  # type: ignore[no-untyped-def]
    args = {
        "granted": True,
        "revoked": False,
        "ends_at": None,
        "level": LevelId.NOTABLE,
        "badges": NONE,
        "paused": False,
        "now": NOW,
        **kw,
    }
    return r.state_of(r.BY_ID[reward_id], **args)


def test_states_cover_the_lifecycle() -> None:
    S = r.RewardState
    assert _state("featured_frame", granted=False, level=LevelId.NEW) == S.LOCKED
    assert _state("featured_frame", granted=False) == S.AVAILABLE
    assert _state("featured_frame", granted=False, paused=True) == S.LOCKED
    assert _state("featured_frame") == S.UNLOCKED
    # Permanent: a later demotion keeps it.
    assert _state("featured_frame", level=LevelId.APPRENTICE) == S.UNLOCKED
    assert _state("featured_frame", paused=True) == S.PAUSED
    assert _state("featured_frame", revoked=True) == S.REVOKED
    # Conditional.
    assert _state("trusted_seal", level=LevelId.TRUSTED) == S.ACTIVE
    assert _state("trusted_seal", level=LevelId.EXPERT) == S.INACTIVE
    assert _state("trusted_seal", level=LevelId.TRUSTED, paused=True) == S.PAUSED
    # Temporary, in UTC, independent of the level once granted.
    end = NOW + timedelta(days=1)
    assert _state("level_spotlight", ends_at=end, level=LevelId.APPRENTICE) == S.ACTIVE
    assert _state("level_spotlight", ends_at=NOW) == S.EXPIRED
    assert _state("level_spotlight", ends_at=end, paused=True) == S.PAUSED
    assert _state("level_spotlight", ends_at=NOW - timedelta(days=1), paused=True) == S.EXPIRED


def test_public_marks_only_from_held_public_rewards() -> None:
    grants = [
        ("featured_frame", False, None),
        ("trusted_seal", False, None),
        ("sustained_quality", True, None),  # revoked
        ("level_spotlight", False, NOW + timedelta(days=3)),  # not a mark
    ]
    assert r.public_marks(grants, level=LevelId.TRUSTED, badges=NONE, now=NOW) == [
        r.Benefit.PUBLIC_FRAME,
        r.Benefit.PUBLIC_SEAL,
    ]
    assert r.public_marks(grants, level=LevelId.EXPERT, badges=NONE, now=NOW) == [
        r.Benefit.PUBLIC_FRAME
    ]


def test_public_revoke_reason_hides_security_detail() -> None:
    assert r.public_reason(r.RewardRevokeReason.FRAUD_CONFIRMED) == "integrity_review"
    assert r.public_reason(r.RewardRevokeReason.BADGE_REVOKED) == "integrity_review"
    assert r.public_reason(r.RewardRevokeReason.TECHNICAL_ERROR) == "technical_error"


# --- spotlight ------------------------------------------------------------------------------

F, R = sp.SpotlightSection.FEATURED, sp.SpotlightSection.RISING


def _cand(  # type: ignore[no-untyped-def]
    level=LevelId.NOTABLE, sections=(F,), last=None, week=0, previous=False
) -> sp.SpotlightCandidate:
    return sp.SpotlightCandidate(
        account_id=uuid.uuid4(),
        handle=uuid.uuid4(),
        level=level,
        sections=frozenset(sections),
        last_featured_at=last,
        runs_last_week=week,
        in_previous_run=previous,
    )


def test_policy_is_valid_and_versioned() -> None:
    p = sp.load_rewards_policy()
    assert p.version == "rwd-1"
    with pytest.raises(ValueError):
        sp.with_overrides(p, featured_slots=0)
    with pytest.raises(ValueError):
        sp.with_overrides(p, run_retention_days=3)


def test_selection_is_deterministic_and_bounded() -> None:
    p = sp.load_rewards_policy()
    pool = [_cand(level=LevelId(3 + i % 4)) for i in range(30)]
    a = sp.select(pool, p, "seed")
    assert a == sp.select(pool, p, "seed")
    featured = [x for x in a if x.section == F]
    assert len(featured) == p.featured_slots
    assert [x.slot for x in featured] == list(range(1, p.featured_slots + 1))


def test_never_featured_and_least_recent_go_first() -> None:
    p = sp.with_overrides(sp.load_rewards_policy(), featured_slots=2)
    old = _cand(last=NOW - timedelta(days=6))
    recent = _cand(last=NOW - timedelta(hours=6))
    fresh = _cand()
    picks = sp.select([recent, old, fresh], p, "s")
    assert [x.candidate for x in picks] == [fresh, old]


def test_weekly_cap_and_no_two_runs_in_a_row_when_others_wait() -> None:
    p = sp.with_overrides(sp.load_rewards_policy(), featured_slots=1)
    capped = _cand(week=p.max_runs_per_week)
    assert sp.select([capped], p, "s") == []
    previous = _cand(previous=True)
    waiting = _cand(last=NOW)
    assert [x.candidate for x in sp.select([previous, waiting], p, "s")] == [waiting]
    # Alone in the pool, the previous one may stay.
    assert [x.candidate for x in sp.select([previous], p, "s")] == [previous]


def test_level_diversity_in_featured() -> None:
    p = sp.with_overrides(sp.load_rewards_policy(), featured_slots=4)
    top = [_cand(level=LevelId.REFERENCE) for _ in range(6)]
    mid = [_cand(level=LevelId.NOTABLE, last=NOW) for _ in range(6)]
    picks = sp.select(top + mid, p, "s")
    levels = [x.candidate.level for x in picks if x.section == F]
    assert levels.count(LevelId.REFERENCE) == 2 and levels.count(LevelId.NOTABLE) == 2


def test_one_section_per_run_featured_first() -> None:
    p = sp.load_rewards_policy()
    both = _cand(sections=(F, R))
    rising = _cand(level=LevelId.APPRENTICE, sections=(R,))
    picks = {x.candidate.account_id: x.section for x in sp.select([both, rising], p, "s")}
    assert picks == {both.account_id: F, rising.account_id: R}


def test_rotation_gives_everybody_a_turn() -> None:
    p = sp.with_overrides(sp.load_rewards_policy(), featured_slots=2)
    pool = [_cand() for _ in range(6)]
    seen: set[uuid.UUID] = set()
    previous: set[uuid.UUID] = set()
    last: dict[uuid.UUID, datetime] = {}
    for run in range(3):
        at = NOW + timedelta(hours=6 * run)
        current = [
            replace(
                c, last_featured_at=last.get(c.account_id), in_previous_run=c.account_id in previous
            )
            for c in pool
        ]
        picks = sp.select(current, p, at.isoformat())
        previous = {x.candidate.account_id for x in picks}
        for account in previous:
            last[account] = at
        seen |= previous
    assert seen == {c.account_id for c in pool}


def test_viewer_order_is_stable_per_viewer_and_differs_between_viewers() -> None:
    handles = [uuid.uuid4() for _ in range(8)]
    a, b = uuid.uuid4(), uuid.uuid4()
    assert sp.viewer_order(handles, a, 1) == sp.viewer_order(handles, a, 1)
    assert sorted(sp.viewer_order(handles, a, 1)) == sorted(handles)
    assert sp.viewer_order(handles, a, 1) != sp.viewer_order(handles, b, 1)


def test_falling_back_to_a_level_passed_over_opens_no_window() -> None:
    existing = frozenset({("level_spotlight", "level-5"), ("featured_frame", "once")})
    assert "level_spotlight" not in {p.reward_id for p in _due(LevelId.NOTABLE, existing=existing)}
    assert "level_spotlight" not in {p.reward_id for p in _due(LevelId.EXPERT, existing=existing)}


def test_resting_beats_level_diversity() -> None:
    """C-01: a candidate of the previous run never takes the slot of a rested one."""
    p = sp.load_rewards_policy()  # 8 featured slots, cap 4 per level
    rested_l3 = [_cand(level=LevelId.NOTABLE, last=NOW - timedelta(days=1)) for _ in range(8)]
    previous_l4 = [_cand(level=LevelId.EXPERT, last=NOW, previous=True) for _ in range(4)]
    picks = sp.select(rested_l3 + previous_l4, p, "s")
    assert {x.candidate.account_id for x in picks} == {c.account_id for c in rested_l3}
