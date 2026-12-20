"""Closed vocabularies of the safety module (Phase 8, ADR 0021). Stable ids, never UI text."""

from enum import StrEnum

SAFETY_POLICY_VERSION = "saf-1"


class Capability(StrEnum):
    """What a restriction can take away from an account (checked in the backend, never the UI)."""

    DISCOVER = "discover"  # be a candidate: pair generation, recommendations, being shown
    EVALUATE = "evaluate"  # act as Cupido: assignments and votes
    CONTACT = "contact"  # decide on recommendations, matches, future chat
    PUBLISH = "publish"  # change public profile content (texts, photos)


class RestrictionKind(StrEnum):
    PUBLISH = "publish"
    EVALUATE = "evaluate"
    DISCOVER = "discover"
    CONTACT = "contact"
    SUSPENSION = "suspension"  # all capabilities; only safety/account/appeal routes remain


class RestrictionStatus(StrEnum):
    ACTIVE = "active"  # in force while `ends_at IS NULL OR ends_at > now` (evaluated at READ time)
    REVOKED = "revoked"  # lifted by an authorised moderator (or an upheld appeal)
    EXPIRED = "expired"  # bookkeeping only: set by reconcile after `ends_at` (never required)


class BlockStatus(StrEnum):
    ACTIVE = "active"
    LIFTED = "lifted"


class BlockSource(StrEnum):
    PROFILE = "profile"
    CUPID_PAIR = "cupid_pair"
    RECOMMENDATION = "recommendation"
    CONNECTION = "connection"
    SAFETY_CENTER = "safety_center"
    REPORT = "report"


class TargetKind(StrEnum):
    """What a block or a report points at. The client never sends another person's account id."""

    ASSIGNMENT_MEMBER = "assignment_member"  # a person shown in a Cupido pair (id + side a|b)
    RECOMMENDATION = "recommendation"  # the other person of one of my recommendations
    MATCH = "match"  # the other person of one of my connections
    PHOTO = "photo"  # a photo of the person behind one of the above (+ position)
    PROFILE = "profile"  # the public profile of the person behind one of the above
    MESSAGE = "message"  # a message the other person sent me in one of my chats (Phase 9)
    CONVERSATION = "conversation"  # my chat (= my match id): the person behind it (Phase 9)


class InteractionContext(StrEnum):
    """Where an interaction between two accounts happens (central policy, ADR 0021 §4)."""

    PAIR_GENERATION = "pair_generation"
    ASSIGNMENT = "assignment"  # a Cupido sees a pair (cupid ↔ each member)
    EVALUATION = "evaluation"
    RECOMMENDATION = "recommendation"
    DECISION = "decision"
    MATCH = "match"
    MATCH_PHOTO = "match_photo"
    PROFILE_VIEW = "profile_view"
    CHAT = "chat"  # Phase 9
    NOTIFICATION = "notification"  # Phase 12
    REWARD = "reward"  # Phase 11


class SafetyEventKind(StrEnum):
    USER_BLOCKED = "user_blocked"
    USER_UNBLOCKED = "user_unblocked"
    RESTRICTION_APPLIED = "restriction_applied"
    RESTRICTION_REVOKED = "restriction_revoked"
    RESTRICTION_EXPIRED = "restriction_expired"
    SAFETY_EXIT = "safety_exit"  # a Cupido left a pair through block/report (no vote)


def sql_in(values: type[StrEnum]) -> str:
    """`'a', 'b'` for CHECK constraints (models and migration stay in step with the enums)."""
    return ", ".join(f"'{v.value}'" for v in values)
