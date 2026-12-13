"""Pure tests of fingerprints and the material-change / new-cycle rules (ADR 0018)."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from cupid_api.modules.evaluations.domain.cycles import fingerprint, material_change, new_cycle_due
from cupid_api.modules.evaluations.domain.model import (
    CycleInfo,
    CycleStatus,
    Fingerprint,
    PresentationFacts,
)
from cupid_api.modules.evaluations.domain.policy import CyclePolicy

POL = CyclePolicy()
NOW = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)

BIO = "Me encanta el senderismo, la cocina casera y los domingos de cine. Soy de Sevilla."
FACTS = PresentationFacts(
    photo_ids=("p1", "p2", "p3"),
    bio=BIO,
    tags=frozenset({"i:hiking", "i:cooking", "l:vegan", "t:curious"}),
    prompts=("Mi plan perfecto: una ruta y cena tranquila", "Me hace reír: los chistes malos"),
    locality_id="28079",
)


def fp(**kw: object) -> Fingerprint:
    return fingerprint(replace(FACTS, **kw))  # type: ignore[arg-type]


def test_fingerprint_has_no_text_and_short_hashes() -> None:
    f = fingerprint(FACTS)
    dumped = f.dumps()
    for word in ("senderismo", "cocina", "Sevilla", "ruta", "chistes"):
        assert word.lower() not in dumped.lower()
    assert all(len(h) == 8 and int(h, 16) >= 0 for h in f.bio | f.prompts)
    assert json.loads(dumped)["photos"] == ["p1", "p2", "p3"]
    assert Fingerprint.from_json(json.loads(dumped)) == f


def test_fingerprint_stable_and_normalised() -> None:
    assert fingerprint(FACTS) == fingerprint(FACTS)
    assert fingerprint(FACTS).dumps() == fingerprint(FACTS).dumps()
    a = fp(bio="Canción, ÁRBOL y a! Me 12")
    b = fp(bio="cancion arbol me 12")
    assert a.bio == b.bio  # case, accents and punctuation ignored; one-letter words dropped
    assert len(a.bio) == 4
    assert fp(bio="").bio == frozenset()


def test_identical_is_minor() -> None:
    assert material_change(fp(), fp(), POL) == ()


def test_both_empty_sets_are_no_change() -> None:
    empty = fp(photo_ids=(), bio="", tags=frozenset(), prompts=(), locality_id=None)
    assert material_change(empty, empty, POL) == ()


def test_minor_edits_do_not_reset() -> None:
    cur = fp(
        bio=BIO + " Y me gusta viajar.",
        tags=FACTS.tags | {"i:travel"},
        photo_ids=("p1", "p3", "p2"),  # reordered but same main photo
        prompts=("Mi plan perfecto: una ruta y cena tranquila", "Me hace reír: los chistes malos!"),
    )
    assert material_change(fp(), cur, POL) == ()


def test_main_photo_change_is_material() -> None:
    assert material_change(fp(), fp(photo_ids=("p2", "p1", "p3")), POL) == ("photos",)


def test_photo_set_replaced_is_material_and_added_photo_is_not() -> None:
    assert material_change(fp(), fp(photo_ids=("p1", "p4", "p5", "p6")), POL) == ("photos",)
    assert material_change(fp(), fp(photo_ids=("p1", "p2", "p3", "p4")), POL) == ()


def test_photos_from_none_to_some_is_material() -> None:
    assert material_change(fp(photo_ids=()), fp(), POL) == ("photos",)


def test_bio_rewrite_is_material() -> None:
    cur = fp(bio="Trabajo en finanzas, corro maratones y colecciono vinilos antiguos.")
    assert material_change(fp(), cur, POL) == ("bio",)


def test_bio_jaccard_threshold_exact() -> None:
    base = Fingerprint((), frozenset("abcd"), frozenset(), frozenset(), None)
    half = Fingerprint((), frozenset("abxy"), frozenset(), frozenset(), None)  # 2/6 = 0.33
    keep = Fingerprint((), frozenset("abcx"), frozenset(), frozenset(), None)  # 3/5 = 0.6
    assert material_change(base, half, POL) == ("bio",)
    assert material_change(base, keep, POL) == ()
    exact = Fingerprint((), frozenset("ab"), frozenset(), frozenset(), None)  # 2/4 = 0.5
    assert material_change(base, exact, POL) == ()  # strictly below the minimum is material


def test_tags_prompts_and_locality() -> None:
    cur = fp(tags=frozenset({"x:1", "x:2", "x:3"}))
    assert material_change(fp(), cur, POL) == ("tags",)
    cur = fp(prompts=("Nada que ver con antes en absoluto",))
    assert material_change(fp(), cur, POL) == ("prompts",)
    assert material_change(fp(), fp(locality_id="08019"), POL) == ("locality",)
    assert material_change(fp(), fp(locality_id=None), POL) == ("locality",)


def test_multiple_reasons_in_fixed_order() -> None:
    cur = fp(photo_ids=("z",), locality_id="1", tags=frozenset({"q"}))
    assert material_change(fp(), cur, POL) == ("photos", "tags", "locality")


def cyc(**kw: object) -> CycleInfo:
    base = CycleInfo(1, NOW - timedelta(days=20), 3, None)
    return replace(base, **kw)  # type: ignore[arg-type]


def test_no_new_cycle_without_change() -> None:
    assert not new_cycle_due(cyc(), NOW, POL).due


def test_material_change_needs_votes_and_interval() -> None:
    changed = NOW - timedelta(days=2)
    v = new_cycle_due(cyc(material_change_at=changed), NOW, POL)
    assert (v.due, v.reason, v.close_status) == (True, "material_change", CycleStatus.SUPERSEDED)
    assert not new_cycle_due(cyc(material_change_at=changed, votes=0), NOW, POL).due
    young = cyc(opened_at=NOW - timedelta(days=13, hours=23), material_change_at=changed)
    assert not new_cycle_due(young, NOW, POL).due
    exact = cyc(opened_at=NOW - timedelta(days=14), material_change_at=changed)
    assert new_cycle_due(exact, NOW, POL).due


def test_expiry_by_age() -> None:
    old = cyc(opened_at=NOW - timedelta(days=180))
    v = new_cycle_due(old, NOW, POL)
    assert (v.due, v.reason, v.close_status) == (True, "expired", CycleStatus.EXPIRED)
    assert not new_cycle_due(cyc(opened_at=NOW - timedelta(days=179)), NOW, POL).due
    assert not new_cycle_due(replace(old, votes=0), NOW, POL).due


def test_expiry_precedes_material_change() -> None:
    both = cyc(opened_at=NOW - timedelta(days=200), material_change_at=NOW - timedelta(days=1))
    assert new_cycle_due(both, NOW, POL).reason == "expired"


def test_never_beyond_max_cycles() -> None:
    last = cyc(cycle=3, material_change_at=NOW - timedelta(days=1))
    assert not new_cycle_due(last, NOW, POL).due
    assert not new_cycle_due(replace(last, opened_at=NOW - timedelta(days=400)), NOW, POL).due
    assert new_cycle_due(replace(last, cycle=2), NOW, POL).due
    assert not new_cycle_due(replace(last, cycle=2, status=CycleStatus.SUPERSEDED), NOW, POL).due
    assert new_cycle_due(replace(last, cycle=1), NOW, replace(POL, max_cycles=2)).due
    assert not new_cycle_due(replace(last, cycle=2), NOW, replace(POL, max_cycles=2)).due
