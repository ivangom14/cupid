"""Report category catalogue (ADR 0022 §3): priority, grouping family, allowed targets."""

from dataclasses import dataclass

from cupid_api.modules.moderation.domain.vocabulary import Priority, ReportCategory
from cupid_api.modules.safety.domain.vocabulary import TargetKind

PERSON_TARGETS = frozenset(
    {
        TargetKind.ASSIGNMENT_MEMBER,
        TargetKind.RECOMMENDATION,
        TargetKind.MATCH,
        TargetKind.CONVERSATION,  # Phase 9: the person behind one of my chats
        TargetKind.MESSAGE,  # Phase 9: a message the other person sent me
    }
)
PHOTO_TARGETS = frozenset({TargetKind.PHOTO})
PROFILE_TARGETS = frozenset({TargetKind.PROFILE})
ALL_TARGETS = PERSON_TARGETS | PHOTO_TARGETS | PROFILE_TARGETS


@dataclass(frozen=True)
class CategoryInfo:
    id: ReportCategory
    priority: Priority
    family: str
    targets: frozenset[TargetKind]
    restricted: bool = False  # restricted case procedure (supervisors only)


_C = ReportCategory
_P = Priority
CATEGORIES: dict[ReportCategory, CategoryInfo] = {
    c.id: c
    for c in (
        CategoryInfo(
            _C.UNDERAGE,
            _P.CRITICAL,
            "minor",
            PERSON_TARGETS | PHOTO_TARGETS | PROFILE_TARGETS,
            True,
        ),
        CategoryInfo(_C.THREATS, _P.CRITICAL, "violence", PERSON_TARGETS),
        CategoryInfo(_C.SAFETY_RISK, _P.CRITICAL, "violence", PERSON_TARGETS),
        CategoryInfo(
            _C.SEXUAL_CONTENT, _P.HIGH, "sexual", PERSON_TARGETS | PHOTO_TARGETS | PROFILE_TARGETS
        ),
        CategoryInfo(
            _C.FAKE_PROFILE, _P.HIGH, "identity", PERSON_TARGETS | PHOTO_TARGETS | PROFILE_TARGETS
        ),
        CategoryInfo(_C.SCAM, _P.HIGH, "fraud", PERSON_TARGETS | PROFILE_TARGETS),
        CategoryInfo(_C.HARASSMENT, _P.HIGH, "abuse", PERSON_TARGETS),
        CategoryInfo(_C.HATE, _P.NORMAL, "abuse", PERSON_TARGETS | PHOTO_TARGETS | PROFILE_TARGETS),
        CategoryInfo(_C.ABUSIVE_BEHAVIOUR, _P.NORMAL, "abuse", PERSON_TARGETS),
        CategoryInfo(_C.INAPPROPRIATE_PHOTOS, _P.NORMAL, "content", PHOTO_TARGETS),
        CategoryInfo(_C.UNAUTHORIZED_PHOTOS, _P.HIGH, "identity", PHOTO_TARGETS),
        CategoryInfo(_C.SPAM, _P.LOW, "fraud", PERSON_TARGETS | PROFILE_TARGETS),
        CategoryInfo(_C.OTHER, _P.LOW, "other", ALL_TARGETS),
        # mod-2 (Phase 15, ADR 0035). PERSON_TARGETS already includes message and conversation.
        CategoryInfo(_C.IMPERSONATION, _P.HIGH, "identity", PERSON_TARGETS | PHOTO_TARGETS),
        CategoryInfo(_C.EXTORTION, _P.CRITICAL, "violence", PERSON_TARGETS),
        CategoryInfo(
            _C.NON_CONSENSUAL_INTIMATE,
            _P.CRITICAL,
            "intimate",
            PERSON_TARGETS | PHOTO_TARGETS,
            True,
        ),
        CategoryInfo(
            _C.CHILD_SEXUAL_EXPLOITATION,
            _P.CRITICAL,
            "minor",
            PERSON_TARGETS | PHOTO_TARGETS,
            True,
        ),
    )
}

# Own, higher daily cap so that nobody is prevented from communicating a danger (ADR 0022 §11).
CRITICAL_CATEGORIES = frozenset(
    c.id for c in CATEGORIES.values() if c.priority == Priority.CRITICAL
)


# Categories whose cases follow the restricted procedure (supervisors only).
RESTRICTED_CATEGORIES = frozenset(c.id for c in CATEGORIES.values() if c.restricted)


def category_allows(category: ReportCategory, kind: TargetKind) -> bool:
    return kind in CATEGORIES[category].targets


def parse_category(value: str) -> ReportCategory | None:
    try:
        return ReportCategory(value)
    except ValueError:
        return None
