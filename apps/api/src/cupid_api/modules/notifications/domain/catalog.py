"""Catalog `ntf-cat-1` of notification kinds (ADR 0027 §3). Pure: no I/O.

Every kind declares its category, priority, channels, grouping, expiry, navigation target and
privacy class. Business modules never create notifications: the notifications module derives them
from REAL events of the other modules (see ADR 0027 §4 for the source of each kind). Adding or
changing a kind requires a new `CATALOG_VERSION`.

NotificationPrivacy (ADR 0027 §8):
* Stored notifications keep codes, catalog names and ids only (never names of people, message
  bodies, report contents or moderation internals).
* Push texts depend on the recipient's `push_mode`; `PERSONAL` kinds may show a FIRST NAME only in
  `detailed` mode; `ACCOUNT` kinds never show details on the lock screen.
* Nothing ever reveals a decline, a block, a match ended by the other person, a vote, a counter of
  others or who reported whom.
"""

from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

CATALOG_VERSION = "ntf-cat-1"


class NotificationCategory(StrEnum):
    RECOMMENDATIONS = "recommendations"  # «Para ti»
    MATCHES = "matches"  # new connections
    MESSAGES = "messages"  # chat (push only; the in-app channel is the «Mensajes» tab)
    CUPID = "cupid"  # activity as Cupido
    ACHIEVEMENTS = "achievements"  # levels, badges, ranking
    REWARDS = "rewards"
    ACCOUNT = "account"  # security and moderation notices (in-app mandatory)


class NotificationPriority(StrEnum):
    CRITICAL = "critical"  # security: ignores quiet hours, pause and caps (never privacy)
    HIGH = "high"  # messages, matches, moderation notices: grouped, never capped by count
    NORMAL = "normal"  # relevant activity
    LOW = "low"  # achievements and secondary activity: strict caps


class NotificationChannel(StrEnum):
    IN_APP = "in_app"
    PUSH = "push"


class NotificationPrivacy(StrEnum):
    NEUTRAL = "neutral"  # no third person involved
    PERSONAL = "personal"  # concerns another person: first name only in `detailed` push
    ACCOUNT = "account"  # account/security/moderation: always generic on the lock screen


class NotificationTargetKind(StrEnum):
    """Internal destinations. The client maps each kind to ONE route of its own and validates the
    ref (uuid or catalog id); the server never returns paths or URLs."""

    NONE = "none"
    FOR_YOU = "for_you"
    CONNECTION = "connection"  # ref: match id
    CONVERSATION = "conversation"  # ref: match id
    CUPID_ACTIVITY = "cupid_activity"
    REPUTATION = "reputation"
    BADGES = "badges"
    RANKING = "ranking"
    REWARDS = "rewards"
    REWARD = "reward"  # ref: reward catalog id
    ACCOUNT_SESSIONS = "account_sessions"
    ACCOUNT_SECURITY = "account_security"
    SAFETY_MEASURES = "safety_measures"


class NotificationIcon(StrEnum):
    """Icon keys; the app maps them to its icon set."""

    RECOMMENDATION = "recommendation"
    CONNECTION = "connection"
    MESSAGE = "message"
    CUPID = "cupid"
    LEVEL = "level"
    BADGE = "badge"
    RANKING = "ranking"
    REWARD = "reward"
    SECURITY = "security"
    NOTICE = "notice"


class NotificationKind(StrEnum):
    RECOMMENDATION_NEW = "recommendation.new"
    MATCH_NEW = "match.new"
    CHAT_MESSAGE = "chat.message"
    CUPID_IMPACT = "cupid.impact"
    REPUTATION_LEVEL_UP = "reputation.level_up"
    REPUTATION_BADGE = "reputation.badge"
    REPUTATION_RANKING_TOP = "reputation.ranking_top"
    REWARD_UNLOCKED = "reward.unlocked"
    REWARD_EXPIRING = "reward.expiring"
    REWARD_REVOKED = "reward.revoked"
    ACCOUNT_NEW_LOGIN = "account.new_login"
    ACCOUNT_PASSWORD_CHANGED = "account.password_changed"  # noqa: S105
    ACCOUNT_SESSIONS_REVOKED = "account.sessions_revoked"
    ACCOUNT_SESSION_PROTECTED = "account.session_protected"
    MODERATION_NOTICE = "moderation.notice"
    MODERATION_APPEAL_RESOLVED = "moderation.appeal_resolved"


@dataclass(frozen=True, slots=True)
class KindSpec:
    kind: NotificationKind
    category: NotificationCategory
    priority: NotificationPriority
    channels: frozenset[NotificationChannel]
    privacy: NotificationPrivacy
    target: NotificationTargetKind
    icon: NotificationIcon
    # Unread in-app notifications of the same kind and recipient created within this window are
    # merged into one (counter + latest refs). None = never grouped.
    group_window: timedelta | None
    # After this the notification is shown as expired (not navigable). None = never expires.
    expires_after: timedelta | None
    # A push older than this is never sent (cancelled `expired`).
    push_ttl: timedelta
    # Minimum time between two notifications of this kind to the same person (beyond dedupe).
    min_interval: timedelta | None = None


_H = timedelta(hours=1)
_D = timedelta(days=1)
_BOTH = frozenset({NotificationChannel.IN_APP, NotificationChannel.PUSH})
_PUSH = frozenset({NotificationChannel.PUSH})
# Short aliases for the table below only.
K, C, P = NotificationKind, NotificationCategory, NotificationPriority
V, T, Ic = NotificationPrivacy, NotificationTargetKind, NotificationIcon

CATALOG: dict[NotificationKind, KindSpec] = {
    spec.kind: spec
    for spec in (
        KindSpec(
            K.RECOMMENDATION_NEW, C.RECOMMENDATIONS, P.NORMAL, _BOTH,
            V.PERSONAL, T.FOR_YOU, Ic.RECOMMENDATION,
            group_window=6 * _H, expires_after=14 * _D, push_ttl=12 * _H,
        ),
        KindSpec(
            K.MATCH_NEW, C.MATCHES, P.HIGH, _BOTH, V.PERSONAL,
            T.CONNECTION, Ic.CONNECTION,
            group_window=None, expires_after=None, push_ttl=_D,
        ),
        KindSpec(
            K.CHAT_MESSAGE, C.MESSAGES, P.HIGH, _PUSH,
            V.PERSONAL, T.CONVERSATION, Ic.MESSAGE,
            group_window=None, expires_after=None, push_ttl=_H,
        ),
        KindSpec(
            K.CUPID_IMPACT, C.CUPID, P.LOW, _BOTH, V.NEUTRAL,
            T.CUPID_ACTIVITY, Ic.CUPID,
            group_window=_D, expires_after=30 * _D, push_ttl=12 * _H,
        ),
        KindSpec(
            K.REPUTATION_LEVEL_UP, C.ACHIEVEMENTS, P.LOW, _BOTH,
            V.NEUTRAL, T.REPUTATION, Ic.LEVEL,
            group_window=None, expires_after=None, push_ttl=_D,
        ),
        KindSpec(
            K.REPUTATION_BADGE, C.ACHIEVEMENTS, P.LOW, _BOTH, V.NEUTRAL,
            T.BADGES, Ic.BADGE,
            group_window=_H, expires_after=None, push_ttl=_D,
        ),
        KindSpec(
            K.REPUTATION_RANKING_TOP, C.ACHIEVEMENTS, P.LOW, _BOTH,
            V.NEUTRAL, T.RANKING, Ic.RANKING,
            group_window=None, expires_after=7 * _D, push_ttl=12 * _H,
            min_interval=30 * _D,
        ),
        KindSpec(
            K.REWARD_UNLOCKED, C.REWARDS, P.LOW, _BOTH, V.NEUTRAL,
            T.REWARD, Ic.REWARD,
            group_window=_H, expires_after=None, push_ttl=_D,
        ),
        KindSpec(
            K.REWARD_EXPIRING, C.REWARDS, P.LOW, _BOTH, V.NEUTRAL,
            T.REWARD, Ic.REWARD,
            group_window=None, expires_after=3 * _D, push_ttl=12 * _H,
        ),
        KindSpec(
            K.REWARD_REVOKED, C.REWARDS, P.NORMAL, _BOTH, V.NEUTRAL,
            T.REWARD, Ic.REWARD,
            group_window=None, expires_after=None, push_ttl=_D,
        ),
        KindSpec(
            K.ACCOUNT_NEW_LOGIN, C.ACCOUNT, P.CRITICAL, _BOTH, V.ACCOUNT,
            T.ACCOUNT_SESSIONS, Ic.SECURITY,
            group_window=None, expires_after=None, push_ttl=_D,
        ),
        KindSpec(
            K.ACCOUNT_PASSWORD_CHANGED, C.ACCOUNT, P.CRITICAL, _BOTH,
            V.ACCOUNT, T.ACCOUNT_SECURITY, Ic.SECURITY,
            group_window=None, expires_after=None, push_ttl=_D,
        ),
        KindSpec(
            K.ACCOUNT_SESSIONS_REVOKED, C.ACCOUNT, P.CRITICAL, _BOTH,
            V.ACCOUNT, T.ACCOUNT_SESSIONS, Ic.SECURITY,
            group_window=None, expires_after=None, push_ttl=_D,
        ),
        KindSpec(
            K.ACCOUNT_SESSION_PROTECTED, C.ACCOUNT, P.CRITICAL, _BOTH,
            V.ACCOUNT, T.ACCOUNT_SESSIONS, Ic.SECURITY,
            group_window=None, expires_after=None, push_ttl=_D,
        ),
        KindSpec(
            K.MODERATION_NOTICE, C.ACCOUNT, P.HIGH, _BOTH, V.ACCOUNT,
            T.SAFETY_MEASURES, Ic.NOTICE,
            group_window=None, expires_after=None, push_ttl=_D,
        ),
        KindSpec(
            K.MODERATION_APPEAL_RESOLVED, C.ACCOUNT, P.HIGH, _BOTH,
            V.ACCOUNT, T.SAFETY_MEASURES, Ic.NOTICE,
            group_window=None, expires_after=None, push_ttl=_D,
        ),
    )
}  # fmt: skip
del K, C, P, V, T, Ic


def spec_of(kind: NotificationKind | str) -> KindSpec:
    return CATALOG[NotificationKind(kind)]


# Categories whose in-app channel cannot be switched off (the center is their persistent record).
MANDATORY_IN_APP: frozenset[NotificationCategory] = frozenset({NotificationCategory.ACCOUNT})
# Categories without an in-app center entry (their in-app channel lives elsewhere).
NO_IN_APP: frozenset[NotificationCategory] = frozenset({NotificationCategory.MESSAGES})


def kinds_of(category: NotificationCategory) -> tuple[NotificationKind, ...]:
    return tuple(k for k, s in CATALOG.items() if s.category == category)


# Notice families of `moderation.notice` (the measure kind is never shown as such).
class NoticeFamily(StrEnum):
    WARNING = "warning"  # aviso
    CORRECTION = "correction"  # please review your profile
    CONTENT_REMOVED = "content_removed"
    RESTRICTION = "restriction"  # temporary limitation of a capability
    SUSPENSION = "suspension"


# moderation `ActionKind` value -> family. Kinds not listed (no_violation, permanent_disable)
# produce no notice: the first has no effect, the second leaves no usable account.
NOTICE_FAMILY_OF_ACTION: dict[str, NoticeFamily] = {
    "warning": NoticeFamily.WARNING,
    "correction_request": NoticeFamily.CORRECTION,
    "content_removal": NoticeFamily.CONTENT_REMOVED,
    "restrict_publish": NoticeFamily.RESTRICTION,
    "restrict_evaluate": NoticeFamily.RESTRICTION,
    "restrict_discover": NoticeFamily.RESTRICTION,
    "restrict_contact": NoticeFamily.RESTRICTION,
    "suspension_temporary": NoticeFamily.SUSPENSION,
    "suspension_indefinite": NoticeFamily.SUSPENSION,
}

# identity `security_events.event_type` -> kind. Everything else is ignored.
SECURITY_EVENT_KIND: dict[str, NotificationKind] = {
    "login": NotificationKind.ACCOUNT_NEW_LOGIN,
    "oidc_login": NotificationKind.ACCOUNT_NEW_LOGIN,
    "password_changed": NotificationKind.ACCOUNT_PASSWORD_CHANGED,
    "password_reset": NotificationKind.ACCOUNT_PASSWORD_CHANGED,
    "sessions_revoked_others": NotificationKind.ACCOUNT_SESSIONS_REVOKED,
    "refresh_reuse_detected": NotificationKind.ACCOUNT_SESSION_PROTECTED,
}
