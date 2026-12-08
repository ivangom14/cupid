"""Runs the shared `contracts/validation-cases.json` (the same file Jest executes)."""

import json
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from cupid_api.modules.profiles.domain.catalog import (
    Gender,
    InterestId,
    LifestyleId,
    PhotoMimeType,
    PhotoModerationStatus,
    PhotoProcessingStatus,
    PromptId,
    TraitId,
)
from cupid_api.modules.profiles.domain.models import (
    About,
    Basics,
    Photo,
    Profile,
    PromptAnswer,
    Roles,
    SearchPreferences,
)
from cupid_api.modules.profiles.domain.rules import (
    RawAbout,
    RawBasics,
    RawCrop,
    RawPhoto,
    RawPreferences,
    RawPrompt,
    compute_completeness,
    parse_birth_date,
    validate_about,
    validate_basics,
    validate_photo,
    validate_preferences,
    validate_prompts,
)

DOC = json.loads(
    (Path(__file__).resolve().parents[4] / "contracts" / "validation-cases.json").read_text(
        encoding="utf-8"
    )
)
TODAY = date.fromisoformat(DOC["today"])
CASES: list[dict[str, Any]] = DOC["cases"]


def _errors(case: dict[str, Any]) -> list[dict[str, str]]:
    section, data = case["section"], case["input"]
    if section == "basics":
        found = validate_basics(
            RawBasics(data["firstName"], data["birthDate"], data["city"], data["gender"]), TODAY
        )
    elif section == "about":
        found = validate_about(
            RawAbout(
                data["bio"],
                data["occupation"],
                data["interests"],
                data["lifestyle"],
                data["traits"],
            )
        )
    elif section == "prompts":
        found = validate_prompts([RawPrompt(p["questionId"], p["answer"]) for p in data["prompts"]])
    elif section == "preferences":
        found = validate_preferences(
            RawPreferences(
                data["genders"],
                data["ageMin"],
                data["ageMax"],
                data["maxDistanceKm"],
                data.get("anyGender", False),
            )
        )
    elif section == "photo":
        crop = data.get("crop")
        found = validate_photo(
            RawPhoto(
                data["mimeType"],
                data["byteSize"],
                data["width"],
                data["height"],
                RawCrop(crop["x"], crop["y"], crop["width"], crop["height"]) if crop else None,
            )
        )
    else:
        msg = f"unexpected section {section}"
        raise AssertionError(msg)
    return [{"field": e.field, "code": e.code.value} for e in found]


def _profile(case: dict[str, Any]) -> Profile:
    data = case["input"]
    b = data["basics"]
    born = parse_birth_date(b["birthDate"]) if b.get("birthDate") else None
    a = data["about"]
    prefs = data["preferences"]
    return Profile(
        id=uuid4(),
        roles=Roles(**case["roles"]),
        basics=Basics(
            b.get("firstName"),
            born,
            b.get("city"),
            Gender(b["gender"]) if b.get("gender") else None,
        ),
        about=About(
            a["bio"],
            a["occupation"],
            [InterestId(i) for i in a["interests"]],
            [LifestyleId(i) for i in a["lifestyle"]],
            [TraitId(i) for i in a["traits"]],
        ),
        prompts=[PromptAnswer(PromptId(p["questionId"]), p["answer"]) for p in data["prompts"]],
        photos=[
            Photo(
                uuid4(),
                i,
                800,
                800,
                PhotoMimeType.JPEG,
                1,
                PhotoProcessingStatus(p["processingStatus"]),
                PhotoModerationStatus(p["moderationStatus"]),
            )
            for i, p in enumerate(data["photos"])
        ],
        preferences=(
            SearchPreferences(
                [Gender(g) for g in prefs["genders"]], 18, 99, 50, prefs.get("anyGender", False)
            )
            if prefs
            else None
        ),
    )


def test_shared_cases_are_numerous_and_named_uniquely() -> None:
    assert len(CASES) >= 40
    names = [c["name"] for c in CASES]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_shared_case(case: dict[str, Any]) -> None:
    if case["section"] == "completeness":
        result = compute_completeness(_profile(case), TODAY)
        assert {
            "cupidReady": result.cupid_ready,
            "seekingReady": result.seeking_ready,
            "missingRequired": [r.value for r in result.missing_required],
            "missingRecommended": [r.value for r in result.missing_recommended],
            "percent": result.percent,
        } == case["expect"]["completeness"]
    else:
        actual = sorted(_errors(case), key=lambda e: (e["field"], e["code"]))
        expected = sorted(case["expect"]["errors"], key=lambda e: (e["field"], e["code"]))
        assert actual == expected
