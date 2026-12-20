"""Report-abuse SIGNALS (ADR 0022 §11). Never conclusions: they inform a moderator and never
change priority, sanction anybody or block a report by themselves."""

from dataclasses import dataclass
from datetime import timedelta

BURST_WINDOW = timedelta(minutes=10)
BURST_THRESHOLD = 3  # reports by the same person inside the window (this one included)
RETALIATION_WINDOW = timedelta(days=7)
NEW_ACCOUNT_AGE = timedelta(days=2)
COORDINATION_WINDOW = timedelta(hours=1)
COORDINATION_THRESHOLD = 3  # new-account reporters about the same person inside the window

DUPLICATE = "duplicate"
BURST = "burst"
RETALIATION = "retaliation"
NEW_ACCOUNT = "new_account"
COORDINATION = "coordination"


@dataclass(frozen=True)
class AbuseInputs:
    duplicate: bool
    recent_reports_by_reporter: int  # inside BURST_WINDOW, this one included
    subject_reported_or_blocked_reporter: bool  # within RETALIATION_WINDOW
    reporter_account_age: timedelta | None
    new_reporters_on_subject: int  # distinct new-account reporters inside COORDINATION_WINDOW


def abuse_signals(i: AbuseInputs) -> list[str]:
    out: list[str] = []
    if i.duplicate:
        out.append(DUPLICATE)
    if i.recent_reports_by_reporter >= BURST_THRESHOLD:
        out.append(BURST)
    if i.subject_reported_or_blocked_reporter:
        out.append(RETALIATION)
    if i.reporter_account_age is not None and i.reporter_account_age < NEW_ACCOUNT_AGE:
        out.append(NEW_ACCOUNT)
    if i.new_reporters_on_subject >= COORDINATION_THRESHOLD:
        out.append(COORDINATION)
    return out
