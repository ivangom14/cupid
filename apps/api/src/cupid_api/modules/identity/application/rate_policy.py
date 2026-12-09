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
    "resend": (Policy(20, 3600), Policy(5, 3600)),
    "login": (Policy(40, 900), Policy(100, 900)),
    "forgot": (Policy(20, 3600), Policy(5, 3600)),
    "reset": (Policy(30, 900), Policy(100, 900)),
    "nonce": (Policy(60, 900), None),
    "oidc": (Policy(40, 900), None),
    "refresh": (Policy(600, 900), None),
    # Per authenticated account (stolen access token must not allow guessing the password).
    "account_verification": (Policy(30, 3600), Policy(5, 3600)),
    "account_password": (Policy(60, 900), Policy(10, 900)),
    "account_deletion": (Policy(60, 900), Policy(5, 900)),
}

# Low per-(email, IP) limit for the credential-guessing scopes: an attacker on another IP cannot
# lock the owner out (the per-email cap above is deliberately high), yet each source is slowed.
PAIR_POLICIES: dict[str, Policy] = {
    "login": Policy(10, 900),
    "verify": Policy(10, 900),
    "reset": Policy(10, 900),
}
# Cumulative wrong codes per account and purpose (resends do not reset it).
CODE_FAILURE_CAP = Policy(20, 86400)
