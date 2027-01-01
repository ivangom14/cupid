"""Rate-limit policies: (limit, window seconds) per scope. Counted per IP and per email HMAC."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Policy:
    limit: int
    window_seconds: int


# scope -> (per IP, per email/account)
POLICIES: dict[str, tuple[Policy, Policy | None]] = {  # (per IP, per email)
    "register": (Policy(20, 3600), Policy(6, 3600)),
    "verify": (Policy(30, 900), Policy(100, 900)),
    # B-02: the per-email cap is a backstop against mail bombing; the per-(email, IP) pair below
    # keeps one source from spending all of it, so the owner can still ask for a code.
    "resend": (Policy(20, 3600), Policy(10, 3600)),
    "login": (Policy(40, 900), Policy(100, 900)),
    "forgot": (Policy(20, 3600), Policy(10, 3600)),
    "reset": (Policy(30, 900), Policy(100, 900)),
    "nonce": (Policy(60, 900), None),
    "oidc": (Policy(40, 900), None),
    "refresh": (Policy(600, 900), None),
    # Per authenticated account (stolen access token must not allow guessing the password).
    "account_verification": (Policy(30, 3600), Policy(5, 3600)),
    "account_password": (Policy(60, 900), Policy(10, 900)),
    "account_deletion": (Policy(60, 900), Policy(5, 900)),
    # Phase 15: public web deletion (per IP and per email/number HMAC, known or not).
    "deletion_request": (Policy(10, 3600), Policy(5, 3600)),
    "deletion_confirm": (Policy(30, 900), Policy(30, 900)),
    "deletion_status": (Policy(60, 900), None),
    # Phase 14B (ADR 0033). Per IP and per number HMAC. Sending also has persistent per-number
    # and global daily caps plus a resend cooldown (settings `sms_*`), checked in the database.
    "phone_code": (Policy(10, 3600), Policy(5, 3600)),
    "phone_verify": (Policy(30, 900), Policy(30, 900)),
    # Per authenticated account: adding/replacing a number or an email address.
    "account_phone_code": (Policy(20, 3600), Policy(5, 3600)),
    "account_phone": (Policy(60, 900), Policy(15, 900)),
    "account_email_code": (Policy(20, 3600), Policy(5, 3600)),
    "account_email": (Policy(60, 900), Policy(15, 900)),
}

# Low per-(email, IP) limit for the credential-guessing scopes: an attacker on another IP cannot
# lock the owner out (the per-email cap above is deliberately high), yet each source is slowed.
PAIR_POLICIES: dict[str, Policy] = {
    "login": Policy(10, 900),
    "verify": Policy(10, 900),
    "reset": Policy(10, 900),
    "resend": Policy(4, 3600),
    "forgot": Policy(4, 3600),
    "phone_code": Policy(3, 3600),
    "phone_verify": Policy(10, 900),
    "deletion_request": Policy(3, 3600),
    "deletion_confirm": Policy(10, 900),
}
# Phase 15: persistent budget of deletion emails per account (silent when spent).
DELETION_EMAIL_COOLDOWN_SECONDS = 60
DELETION_EMAIL_DAILY_CAP = 5
# Phase 14B: wrong SMS codes per number across all its challenges in 24 h (all sources). With
# 5 attempts per code and the per-number send cap this bounds guessing to <= 60 tries a day.
PHONE_CODE_FAILURE_CAP = Policy(60, 86400)
# Cumulative wrong codes per account, purpose AND source (HMAC of the client IP); resends do not
# reset it. Phase 13 (B-02): counted per source so a third party who only knows the email cannot
# make the owner's genuine code fail for 24 h; the per-code attempt limit (5) still applies.
CODE_FAILURE_CAP = Policy(20, 86400)
# Backstop per account and purpose across ALL sources (bounds distributed guessing: at most
# 60 guesses a day on a 10^6 space). Reaching it needs >= 3 sources that each spent their budget.
CODE_FAILURE_ACCOUNT_CAP = Policy(60, 86400)
