"""Notification preferences (ADR 0027 §5). Pure: no I/O.

Stored per account in PostgreSQL (synchronised across devices). Defaults are chosen so that what
matters reaches the person (messages, connections, security) and the rest is rare by design (caps
of `ntf-1`); push content is GENERIC by default, so nothing personal reaches a locked screen until
the person asks for detail.

Rules:
* `account` (security and moderation notices): in-app is mandatory; push can be switched off, but
  security emails of identity are always sent (they are not part of this module).
* `messages`: no in-app entry (the «Mensajes» tab and its unread badge are the in-app channel).
* An unknown category in stored JSON is ignored; a missing one takes its default.
"""

from dataclasses import dataclass, field, replace
from datetime import time
from typing import Any

from cupid_api.modules.notifications.domain.catalog import (
    MANDATORY_IN_APP,
    NO_IN_APP,
    NotificationCategory,
)
from cupid_api.modules.notifications.domain.policy import QuietHours
from cupid_api.modules.notifications.domain.rendering import PushMode


@dataclass(frozen=True, slots=True)
class CategoryChoice:
    in_app: bool
    push: bool


DEFAULT_CHOICES: dict[NotificationCategory, CategoryChoice] = {
    NotificationCategory.RECOMMENDATIONS: CategoryChoice(in_app=True, push=True),
    NotificationCategory.MATCHES: CategoryChoice(in_app=True, push=True),
    NotificationCategory.MESSAGES: CategoryChoice(in_app=False, push=True),
    NotificationCategory.CUPID: CategoryChoice(in_app=True, push=True),
    NotificationCategory.ACHIEVEMENTS: CategoryChoice(in_app=True, push=True),
    NotificationCategory.REWARDS: CategoryChoice(in_app=True, push=True),
    NotificationCategory.ACCOUNT: CategoryChoice(in_app=True, push=True),
}

DEFAULT_QUIET = QuietHours(enabled=False, start=time(23, 0), end=time(8, 0), time_zone="UTC")


@dataclass(frozen=True, slots=True)
class Preferences:
    choices: dict[NotificationCategory, CategoryChoice] = field(
        default_factory=lambda: dict(DEFAULT_CHOICES)
    )
    push_mode: PushMode = PushMode.GENERIC
    quiet: QuietHours = DEFAULT_QUIET

    def in_app(self, category: NotificationCategory) -> bool:
        if category in NO_IN_APP:
            return False
        if category in MANDATORY_IN_APP:
            return True
        return self.choices.get(category, DEFAULT_CHOICES[category]).in_app

    def push(self, category: NotificationCategory) -> bool:
        if self.push_mode == PushMode.OFF:
            return False
        return self.choices.get(category, DEFAULT_CHOICES[category]).push


def in_app_configurable(category: NotificationCategory) -> bool:
    return category not in NO_IN_APP and category not in MANDATORY_IN_APP


def normalize_choices(raw: dict[str, Any] | None) -> dict[NotificationCategory, CategoryChoice]:
    """Stored JSON `{category: {inApp, push}}` -> complete, valid choices (forced values win)."""
    out = dict(DEFAULT_CHOICES)
    for key, value in (raw or {}).items():
        try:
            category = NotificationCategory(key)
        except ValueError:
            continue
        if not isinstance(value, dict):
            continue
        base = out[category]
        in_app = value.get("inApp", base.in_app)
        push = value.get("push", base.push)
        out[category] = CategoryChoice(
            in_app=bool(in_app) if isinstance(in_app, bool) else base.in_app,
            push=bool(push) if isinstance(push, bool) else base.push,
        )
    for category in NO_IN_APP:
        out[category] = replace(out[category], in_app=False)
    for category in MANDATORY_IN_APP:
        out[category] = replace(out[category], in_app=True)
    return out


def dump_choices(choices: dict[NotificationCategory, CategoryChoice]) -> dict[str, dict[str, bool]]:
    return {c.value: {"inApp": v.in_app, "push": v.push} for c, v in choices.items()}
