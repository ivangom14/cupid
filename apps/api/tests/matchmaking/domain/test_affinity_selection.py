from datetime import date
from uuid import UUID

from cupid_api.modules.matchmaking.domain import affinity
from cupid_api.modules.matchmaking.domain.config import DEFAULT_CONFIG, EngineConfig
from cupid_api.modules.matchmaking.domain.exposure import exposure_ok, period_start
from cupid_api.modules.matchmaking.domain.model import PairBucket, PairCandidate, PartnerOption
from cupid_api.modules.matchmaking.domain.selection import choose_partners, rank_for_cupid
from cupid_api.modules.profiles.domain.catalog import Gender, InterestId, LifestyleId, TraitId
from tests.matchmaking.domain.factories import make

Int, L, T = InterestId, LifestyleId, TraitId
CFG = DEFAULT_CONFIG


def test_case_d_no_common_interests_low_but_positive() -> None:
    a = make(interests=frozenset({Int.RUNNING, Int.CYCLING}))
    b = make(gender=Gender.MAN, accepts=(Gender.WOMAN,), interests=frozenset({Int.YOGA}))
    s = affinity.score(affinity.signals(a, b, 2.0), CFG)
    assert 0 < s.total < 500
    assert s.components["interests"] == 0 and s.formula_version == "aff-1"


def test_affinity_deterministic_bounded_and_monotonic() -> None:
    a = make(interests=frozenset({Int.RUNNING, Int.YOGA}), lifestyle=frozenset({L.EARLY_BIRD}))
    same = make(interests=frozenset({Int.RUNNING, Int.YOGA}), lifestyle=frozenset({L.EARLY_BIRD}))
    other = make(interests=frozenset({Int.SURFING}), lifestyle=frozenset({L.NIGHT_OWL}))
    hi = affinity.score(affinity.signals(a, same, 0.0), CFG)
    lo = affinity.score(affinity.signals(a, other, 49.0), CFG)
    assert hi == affinity.score(affinity.signals(a, same, 0.0), CFG)
    assert 0 <= lo.total < hi.total <= 1000


def test_missing_optional_fields_are_not_penalised() -> None:
    a = make(interests=frozenset({Int.RUNNING}), traits=frozenset({T.CALM}))
    rich = make(
        interests=frozenset({Int.RUNNING}),
        traits=frozenset({T.CALM}),
        lifestyle=frozenset({L.EARLY_BIRD}),
    )
    poor = make(interests=frozenset({Int.RUNNING}), traits=frozenset({T.CALM}))
    assert "lifestyle" not in affinity.score(affinity.signals(a, poor, 0), CFG).components
    assert (
        affinity.score(affinity.signals(a, poor, 0), CFG).total
        >= affinity.score(affinity.signals(a, rich, 0), CFG).total
    )
    bare = make()
    s = affinity.score(affinity.signals(a, bare, 0.0), CFG)
    assert set(s.components) == {"proximity"} and s.total == 1000


def _options(n: int, seed_id: UUID | None = None) -> list[PartnerOption]:
    out = []
    for i in range(n):
        f = make(
            gender=Gender.MAN,
            accepts=(Gender.WOMAN,),
            interests=frozenset(list(Int)[i % 5 : i % 5 + 2]),
            account_id=UUID(int=i + 1),
        )
        out.append(
            PartnerOption(f, float(i % 40), active_pairs=i % 7, exposure=i % 9, is_new=i % 11 == 0)
        )
    return out


def test_choose_partners_deterministic_distinct_and_capped() -> None:
    seed = make(interests=frozenset({Int.RUNNING, Int.YOGA}), account_id=UUID(int=999))
    opts = _options(50)
    r1 = choose_partners(seed, opts, CFG, "s")
    r2 = choose_partners(seed, list(reversed(opts)), CFG, "s")
    assert [c.option.facts.account_id for c in r1] == [c.option.facts.account_id for c in r2]
    assert len(r1) == CFG.pairs_per_seed
    assert len({c.option.facts.account_id for c in r1}) == len(r1)
    buckets = [c.bucket for c in r1]
    assert set(buckets) == set(PairBucket) or len(set(buckets)) >= 3


def test_choose_partners_few_options_and_duplicates_and_self() -> None:
    seed = make(account_id=UUID(int=999))
    opts = _options(3)
    res = choose_partners(seed, opts + opts[:1], CFG, "s")
    assert len(res) == 3
    assert choose_partners(seed, [], CFG, "s") == []
    self_opt = PartnerOption(seed, 0.0, 0, 0)
    assert choose_partners(seed, [self_opt], CFG, "s") == []


def test_exposure_bucket_favours_new_and_low_exposure() -> None:
    seed = make(account_id=UUID(int=999))
    cfg = EngineConfig(
        pairs_per_seed=1, bucket_mix={"affinity": 0, "moderate": 0, "explore": 0, "exposure": 1.0}
    )
    opts = [
        PartnerOption(make(gender=Gender.MAN, account_id=UUID(int=i)), 1.0, 5, 20 - i, False)
        for i in range(1, 6)
    ]
    newbie = PartnerOption(make(gender=Gender.MAN, account_id=UUID(int=77)), 1.0, 5, 50, True)
    (pick,) = choose_partners(seed, [*opts, newbie], cfg, "s")
    assert pick.option.facts.account_id == UUID(int=77) and pick.bucket is PairBucket.EXPOSURE


def test_empty_bucket_cedes_quota() -> None:
    seed = make(account_id=UUID(int=999))
    cfg = EngineConfig(
        pairs_per_seed=4, bucket_mix={"affinity": 0, "moderate": 0, "explore": 0, "exposure": 1.0}
    )
    res = choose_partners(seed, _options(10), cfg, "s")
    assert len(res) == 4 and {c.bucket for c in res} == {PairBucket.EXPOSURE}


def _pc(
    i: int, score: int, assigned: int, exp: tuple[int, int], new: bool = False
) -> PairCandidate:
    return PairCandidate(
        UUID(int=i), UUID(int=100 + i), UUID(int=200 + i), score, assigned, exp, (new, False)
    )


def test_rank_for_cupid_order_and_exclusion() -> None:
    cupid = UUID(int=555)
    cands = [
        _pc(1, 900, 0, (50, 50)),  # well exposed
        _pc(2, 100, 5, (1, 40)),  # under target
        _pc(3, 100, 1, (0, 40)),  # under target, less exposed
        _pc(4, 500, 2, (50, 50)),
        PairCandidate(UUID(int=9), cupid, UUID(int=600), 1000, 0),  # contains the cupid
        _pc(5, 50, 0, (2, 2), new=True),
    ]
    ids = [c.pair_id.int for c in rank_for_cupid(cands, CFG, cupid, "s")]
    assert 9 not in ids
    assert ids[:3] == [3, 2, 5]  # under target: lowest exposure first
    assert ids[3:] == [1, 4]  # then fewer assignments
    assert ids == [c.pair_id.int for c in rank_for_cupid(list(reversed(cands)), CFG, cupid, "s")]


def test_evaluation_priority_is_only_a_tie_break_within_the_same_exposure() -> None:
    cupid = UUID(int=555)

    def pc(i: int, exp: tuple[int, int], priority: int, assigned: int = 0) -> PairCandidate:
        return PairCandidate(
            UUID(int=i),
            UUID(int=100 + i),
            UUID(int=200 + i),
            100,
            assigned,
            exp,
            (False, False),
            priority,
        )

    cands = [
        pc(1, (50, 50), 3),  # well exposed people, highest priority: still behind the under-target
        pc(2, (0, 40), 0),  # under target, least exposed, no priority
        pc(3, (4, 40), 2),  # under target, MORE exposed than 2: priority does NOT lift it above 2
        pc(4, (50, 50), 1),
        pc(5, (50, 50), 0),
    ]
    ids = [c.pair_id.int for c in rank_for_cupid(cands, CFG, cupid, "s")]
    assert ids == [2, 3, 1, 4, 5]
    # Among pairs at the SAME exposure level the priority decides.
    same = [pc(6, (2, 40), 0), pc(7, (2, 40), 2), pc(8, (2, 40), 1)]
    assert [c.pair_id.int for c in rank_for_cupid(same, CFG, cupid, "s")] == [7, 8, 6]
    # Without any priority the Phase 5 order is unchanged (least exposed first).
    flat = [pc(c.pair_id.int, c.member_exposures, 0) for c in cands]
    assert [c.pair_id.int for c in rank_for_cupid(flat, CFG, cupid, "s")][:2] == [2, 3]


def test_period_start_and_exposure_ok() -> None:
    assert period_start(date(2026, 12, 11), 7) == date(2026, 12, 7)  # Friday -> Monday
    assert period_start(date(2026, 12, 7), 7) == date(2026, 12, 7)
    assert period_start(date(2026, 12, 13), 7) == date(2026, 12, 7)
    assert period_start(date(2026, 12, 14), 7) == date(2026, 12, 14)
    assert period_start(date(2026, 12, 11), 1) == date(2026, 12, 11)
    assert period_start(date(2026, 12, 11), 14).weekday() == 0
    assert exposure_ok(149, CFG) and not exposure_ok(150, CFG)
