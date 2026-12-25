"""Pure rules of the notifications module (Phase 12, ADR 0027): catalog, texts, policy and
preferences. No database."""

from datetime import UTC, datetime, time, timedelta

import pytest

from cupid_api.modules.notifications.domain import catalog as c
from cupid_api.modules.notifications.domain.devices import (
    PushProviderName,
    fingerprint,
    token_hash,
    valid_token,
)
from cupid_api.modules.notifications.domain.policy import (
    DEFAULT_POLICY,
    PushFacts,
    QuietHours,
    SkipReason,
    in_quiet_hours,
    is_valid_zone,
    next_retry,
    push_decision,
    push_not_before,
    retention_of,
)
from cupid_api.modules.notifications.domain.preferences import (
    DEFAULT_CHOICES,
    Preferences,
    in_app_configurable,
    normalize_choices,
)
from cupid_api.modules.notifications.domain.rendering import (
    PushMode,
    format_day,
    in_app_text,
    push_text,
)

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)

# Words that must never reach a lock screen or the center (privacy, ADR 0027 §8).
_FORBIDDEN = ("rechaz", " bloque", "denunci", "descart", "voto", "puntuación", "%")


def _facts(**kw: object) -> PushFacts:
    base: dict[str, object] = {
        "push_mode_off": False,
        "category_push_on": True,
        "quiet": False,
        "paused": False,
        "sent_last_hour": 0,
        "sent_last_day": 0,
        "low_sent_last_day": 0,
        "kind_sent_last_day": 0,
        "last_same_kind_at": None,
    }
    base.update(kw)
    return PushFacts(**base)  # type: ignore[arg-type]


class TestCatalog:
    def test_every_kind_is_declared_once_with_a_coherent_spec(self) -> None:
        assert set(c.CATALOG) == set(c.NotificationKind)
        for kind, spec in c.CATALOG.items():
            assert spec.kind == kind
            assert spec.channels, kind
            assert spec.push_ttl > timedelta(0)
            if spec.category in c.NO_IN_APP:
                assert c.NotificationChannel.IN_APP not in spec.channels
            if spec.category == c.NotificationCategory.ACCOUNT:
                assert spec.privacy == c.NotificationPrivacy.ACCOUNT

    def test_every_category_has_kinds(self) -> None:
        for category in c.NotificationCategory:
            assert c.kinds_of(category), category

    def test_targets_with_refs(self) -> None:
        assert c.spec_of(c.NotificationKind.MATCH_NEW).target == c.NotificationTargetKind.CONNECTION
        assert (
            c.spec_of(c.NotificationKind.CHAT_MESSAGE).target
            == c.NotificationTargetKind.CONVERSATION
        )
        assert (
            c.spec_of(c.NotificationKind.REWARD_UNLOCKED).target == c.NotificationTargetKind.REWARD
        )
        # A recommendation never points at a concrete person.
        assert (
            c.spec_of(c.NotificationKind.RECOMMENDATION_NEW).target
            == c.NotificationTargetKind.FOR_YOU
        )

    def test_ranking_is_rare(self) -> None:
        spec = c.spec_of(c.NotificationKind.REPUTATION_RANKING_TOP)
        assert spec.priority == c.NotificationPriority.LOW
        assert spec.min_interval is not None and spec.min_interval >= timedelta(days=30)

    def test_no_violation_and_permanent_disable_produce_no_notice(self) -> None:
        assert "no_violation" not in c.NOTICE_FAMILY_OF_ACTION
        assert "permanent_disable" not in c.NOTICE_FAMILY_OF_ACTION

    def test_failed_logins_are_not_notified(self) -> None:
        assert "login_failed" not in c.SECURITY_EVENT_KIND
        assert (
            c.SECURITY_EVENT_KIND["password_reset"] == c.NotificationKind.ACCOUNT_PASSWORD_CHANGED
        )


class TestTexts:
    @pytest.mark.parametrize("kind", list(c.NotificationKind))
    def test_every_kind_has_texts_without_forbidden_content(self, kind: c.NotificationKind) -> None:
        params = {
            "count": 2,
            "name": "Primera conexión",
            "until": "2026-12-31",
            "family": "warning",
        }
        texts = [in_app_text(kind, params)]
        for mode in (PushMode.DETAILED, PushMode.GENERIC):
            t = push_text(kind, params, mode, first_name="Lucía")
            assert t is not None
            texts.append(t)
        for t in texts:
            assert t.title and t.body
            low = (t.title + t.body).lower()
            for word in _FORBIDDEN:
                assert word not in low, (kind, word)

    def test_push_off_sends_nothing(self) -> None:
        assert push_text(c.NotificationKind.MATCH_NEW, {}, PushMode.OFF, "Lucía") is None

    def test_generic_never_shows_a_name(self) -> None:
        for kind in c.NotificationKind:
            t = push_text(kind, {"name": "Buen ojo"}, PushMode.GENERIC, first_name="Lucía")
            assert t is not None
            assert "Lucía" not in t.body and "Buen ojo" not in t.body

    def test_detailed_shows_first_name_only_for_personal_kinds(self) -> None:
        chat = push_text(c.NotificationKind.CHAT_MESSAGE, {"count": 1}, PushMode.DETAILED, "Lucía")
        assert chat is not None and chat.body == "Lucía te ha escrito"
        many = push_text(c.NotificationKind.CHAT_MESSAGE, {"count": 3}, PushMode.DETAILED, "Lucía")
        assert many is not None and many.body == "Lucía: 3 mensajes nuevos"
        rec = push_text(c.NotificationKind.RECOMMENDATION_NEW, {}, PushMode.DETAILED, "Lucía")
        assert rec is not None and "Lucía" not in rec.body

    def test_account_kinds_are_always_generic_on_the_lock_screen(self) -> None:
        for kind in c.kinds_of(c.NotificationCategory.ACCOUNT):
            t = push_text(kind, {"family": "suspension"}, PushMode.DETAILED, "Lucía")
            assert t is not None
            assert "suspend" not in t.body.lower() and "Lucía" not in t.body

    def test_grouped_counts(self) -> None:
        assert in_app_text(c.NotificationKind.RECOMMENDATION_NEW, {"count": 3}).title == (
            "Tienes 3 recomendaciones nuevas"
        )
        assert in_app_text(c.NotificationKind.REPUTATION_BADGE, {"count": 2}).title == (
            "Has conseguido 2 insignias nuevas"
        )

    def test_dates_and_bad_params(self) -> None:
        assert format_day("2026-12-31T10:00:00+00:00") == "31/12/2026"
        assert format_day("nope") == ""
        assert in_app_text(c.NotificationKind.MODERATION_NOTICE, {"family": "??"}).title
        assert in_app_text(c.NotificationKind.REPUTATION_LEVEL_UP, {"count": "x"}).title == (
            "Has subido de nivel"
        )


class TestQuietHours:
    def test_overnight_window(self) -> None:
        q = QuietHours(True, time(23, 0), time(8, 0), "Europe/Madrid")
        assert in_quiet_hours(q, datetime(2026, 12, 24, 22, 30, tzinfo=UTC))  # 23:30 Madrid
        assert in_quiet_hours(q, datetime(2026, 12, 25, 6, 59, tzinfo=UTC))  # 07:59
        assert not in_quiet_hours(q, datetime(2026, 12, 25, 7, 0, tzinfo=UTC))  # 08:00

    def test_daytime_window_and_disabled(self) -> None:
        q = QuietHours(True, time(14, 0), time(16, 0), "UTC")
        assert in_quiet_hours(q, NOW.replace(hour=15))
        assert not in_quiet_hours(q, NOW.replace(hour=16))
        assert not in_quiet_hours(QuietHours(False, time(0), time(23, 59), "UTC"), NOW)
        assert not in_quiet_hours(QuietHours(True, time(9), time(9), "UTC"), NOW)

    def test_dst_follows_the_wall_clock(self) -> None:
        q = QuietHours(True, time(23, 0), time(8, 0), "Europe/Madrid")
        # Summer (UTC+2): 07:30 local = 05:30 UTC; winter (UTC+1): 07:30 local = 06:30 UTC.
        assert in_quiet_hours(q, datetime(2026, 7, 1, 5, 30, tzinfo=UTC))
        assert not in_quiet_hours(q, datetime(2026, 7, 1, 6, 30, tzinfo=UTC))  # 08:30 local
        assert in_quiet_hours(q, datetime(2026, 1, 15, 6, 30, tzinfo=UTC))
        # The night of the change (29/03/2026, 02:00 -> 03:00) is still inside the window.
        assert in_quiet_hours(q, datetime(2026, 3, 29, 1, 30, tzinfo=UTC))

    def test_unknown_zone_falls_back_to_utc_and_is_invalid(self) -> None:
        assert not is_valid_zone("Mars/Base")
        assert not is_valid_zone("../etc/passwd")
        assert is_valid_zone("Europe/Madrid")
        q = QuietHours(True, time(11, 0), time(13, 0), "Mars/Base")
        assert in_quiet_hours(q, NOW)


class TestPushDecision:
    def test_choice_and_privacy_first(self) -> None:
        assert push_decision(c.NotificationKind.MATCH_NEW, _facts(push_mode_off=True), NOW) == (
            SkipReason.PUSH_OFF
        )
        assert push_decision(c.NotificationKind.MATCH_NEW, _facts(category_push_on=False), NOW) == (
            SkipReason.CATEGORY_OFF
        )
        # Even critical respects «no push» (privacy is never bypassed).
        assert push_decision(
            c.NotificationKind.ACCOUNT_NEW_LOGIN, _facts(push_mode_off=True), NOW
        ) == (SkipReason.PUSH_OFF)

    def test_critical_ignores_quiet_pause_and_caps(self) -> None:
        f = _facts(quiet=True, paused=True, sent_last_hour=99, sent_last_day=99)
        assert push_decision(c.NotificationKind.ACCOUNT_PASSWORD_CHANGED, f, NOW) is None

    def test_quiet_and_pause_hold_everything_else(self) -> None:
        assert push_decision(c.NotificationKind.CHAT_MESSAGE, _facts(quiet=True), NOW) == (
            SkipReason.QUIET_HOURS
        )
        assert (
            push_decision(c.NotificationKind.MATCH_NEW, _facts(paused=True), NOW)
            == SkipReason.PAUSED
        )

    def test_high_is_never_capped_by_count(self) -> None:
        f = _facts(sent_last_hour=99, sent_last_day=99, low_sent_last_day=99)
        assert push_decision(c.NotificationKind.CHAT_MESSAGE, f, NOW) is None
        assert push_decision(c.NotificationKind.MATCH_NEW, f, NOW) is None

    def test_caps(self) -> None:
        p = DEFAULT_POLICY
        assert (
            push_decision(
                c.NotificationKind.REWARD_REVOKED, _facts(sent_last_hour=p.max_push_per_hour), NOW
            )
            == SkipReason.CAP_HOUR
        )
        assert (
            push_decision(
                c.NotificationKind.REWARD_REVOKED, _facts(sent_last_day=p.max_push_per_day), NOW
            )
            == SkipReason.CAP_DAY
        )
        assert (
            push_decision(
                c.NotificationKind.REPUTATION_BADGE,
                _facts(low_sent_last_day=p.max_low_push_per_day),
                NOW,
            )
            == SkipReason.CAP_LOW
        )
        assert (
            push_decision(
                c.NotificationKind.RECOMMENDATION_NEW,
                _facts(kind_sent_last_day=p.max_recommendation_push_per_day),
                NOW,
            )
            == SkipReason.CAP_KIND
        )
        assert push_decision(c.NotificationKind.RECOMMENDATION_NEW, _facts(), NOW) is None

    def test_ranking_min_interval(self) -> None:
        recent = _facts(last_same_kind_at=NOW - timedelta(days=10))
        assert (
            push_decision(c.NotificationKind.REPUTATION_RANKING_TOP, recent, NOW)
            == SkipReason.CAP_KIND
        )
        old = _facts(last_same_kind_at=NOW - timedelta(days=31))
        assert push_decision(c.NotificationKind.REPUTATION_RANKING_TOP, old, NOW) is None


class TestTiming:
    def test_chat_grace_and_cooldown(self) -> None:
        p = DEFAULT_POLICY
        assert push_not_before(c.NotificationKind.CHAT_MESSAGE, NOW, None) == NOW + p.chat_grace
        last = NOW - timedelta(seconds=30)
        assert push_not_before(c.NotificationKind.CHAT_MESSAGE, NOW, last) == last + p.chat_cooldown
        assert push_not_before(c.NotificationKind.ACCOUNT_NEW_LOGIN, NOW, None) == NOW

    def test_retry_backoff_and_give_up(self) -> None:
        assert next_retry(0, NOW) is None
        assert next_retry(1, NOW) == NOW + timedelta(seconds=30)
        assert next_retry(len(DEFAULT_POLICY.retry_backoff), NOW) is not None
        assert next_retry(len(DEFAULT_POLICY.retry_backoff) + 1, NOW) is None

    def test_retention(self) -> None:
        assert retention_of(c.NotificationCategory.ACCOUNT) > retention_of(
            c.NotificationCategory.MATCHES
        )


class TestPreferences:
    def test_defaults(self) -> None:
        p = Preferences()
        assert p.push_mode == PushMode.GENERIC
        assert p.push(c.NotificationCategory.MESSAGES) and p.push(c.NotificationCategory.MATCHES)
        assert not p.in_app(c.NotificationCategory.MESSAGES)
        assert p.in_app(c.NotificationCategory.ACCOUNT)
        assert not p.quiet.enabled

    def test_forced_values_win_over_stored_json(self) -> None:
        choices = normalize_choices(
            {
                "account": {"inApp": False, "push": False},
                "messages": {"inApp": True, "push": False},
                "achievements": {"inApp": False, "push": "yes"},
                "unknown": {"inApp": True},
                "rewards": "garbage",
            }
        )
        assert choices[c.NotificationCategory.ACCOUNT].in_app is True
        assert choices[c.NotificationCategory.ACCOUNT].push is False
        assert choices[c.NotificationCategory.MESSAGES].in_app is False
        assert choices[c.NotificationCategory.ACHIEVEMENTS].in_app is False
        assert (
            choices[c.NotificationCategory.ACHIEVEMENTS].push
            is DEFAULT_CHOICES[c.NotificationCategory.ACHIEVEMENTS].push
        )
        assert (
            choices[c.NotificationCategory.REWARDS]
            == DEFAULT_CHOICES[c.NotificationCategory.REWARDS]
        )

    def test_push_off_disables_every_category(self) -> None:
        p = Preferences(push_mode=PushMode.OFF)
        assert not any(p.push(cat) for cat in c.NotificationCategory)

    def test_configurable(self) -> None:
        assert not in_app_configurable(c.NotificationCategory.ACCOUNT)
        assert not in_app_configurable(c.NotificationCategory.MESSAGES)
        assert in_app_configurable(c.NotificationCategory.ACHIEVEMENTS)


class TestDevices:
    def test_tokens(self) -> None:
        assert valid_token(PushProviderName.EXPO, "ExponentPushToken[abcdefghijKLMNOP_-12]")
        assert valid_token(PushProviderName.EXPO, "ExpoPushToken[abcdefghijklmnop]")
        for bad in ("", "ExponentPushToken[]", "ExponentPushToken[a b c d e f g h]", "x" * 300):
            assert not valid_token(PushProviderName.EXPO, bad)

    def test_hash_and_fingerprint(self) -> None:
        h = token_hash("ExponentPushToken[abcdefghijklmnop]")
        assert len(h) == 64 and fingerprint(h) == h[:8]


def test_impact_is_a_daily_digest() -> None:
    from cupid_api.modules.notifications.domain.policy import impact_digest_at

    morning = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
    assert impact_digest_at(morning) == datetime(2026, 3, 2, 18, 0, tzinfo=UTC)
    afternoon = datetime(2026, 3, 2, 13, 0, tzinfo=UTC)  # 13 + 6 > 18: next day
    assert impact_digest_at(afternoon) == datetime(2026, 3, 3, 18, 0, tzinfo=UTC)


def test_cupid_kinds_stay_neutral_on_the_lock_screen_even_in_detailed_mode() -> None:
    for kind in (
        c.NotificationKind.CUPID_IMPACT,
        c.NotificationKind.REPUTATION_LEVEL_UP,
        c.NotificationKind.REWARD_UNLOCKED,
    ):
        t = push_text(kind, {"name": "Cupido experto"}, PushMode.DETAILED, "Lucía")
        assert t is not None
        assert "Cupido" not in t.body and "recomend" not in t.body and "Lucía" not in t.body
