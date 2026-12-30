"""Controlled test accounts (Phase 14, ADR 0032): the ONE definition every module uses.

An address is a *controlled test address* when, after `normalize_email`, it is exactly
`<local>@example.com` with a local part that ENDS in `full` (`nuriafull@example.com`,
`marta.full@example.com`, `full@example.com`). Nothing else qualifies: no subdomains
(`x@mail.example.com`), no look-alike domains (`example.co`, `examp1e.com`, `example.com.es`),
no `full` elsewhere in the local part (`fullnuria@…`, `nuriafuller@…`, `nuriafull+x@…`).

`example.com` is reserved by RFC 2606: nobody can receive mail there, so these addresses never
belong to a real person. Matching the pattern grants NO privilege by itself:

- the pattern only *suppresses* email (no mail can ever be delivered there anyway) and makes a
  PUBLIC sign-up with such an address refuse (`email_reserved`): test accounts are created only
  by the authorised CLI (`make test-account…`, development/test, or staging with explicit opt-in);
- the persistent flag `accounts.is_test_account` (DB CHECK: only on pattern addresses) is what
  isolates the account's cohort (pairs, Cupido, ranking, statistics). It is set only by that CLI
  or by the migration backfill, which never verifies an account.
"""

import re

TEST_ACCOUNT_DOMAIN = "example.com"
# Plain ASCII local part (what `parse_email` keeps after normalization for this domain) that ends
# in `full`. `+` is excluded on purpose: `nuriafull+x@` ends in `x`, and `nuria+full@` would be a
# sub-address of `nuria@`, never a separate controlled account.
_PATTERN = re.compile(r"[a-z0-9._-]*full@example\.com")
# Same rule in PostgreSQL (`~`): used by the CHECK constraint and the migration backfill.
SQL_PATTERN = r"^[a-z0-9._-]*full@example\.com$"


def is_test_account_email(normalized_email: str | None) -> bool:
    """True only for an already-normalized (lower-case, trimmed) address matching the pattern.

    Callers pass `normalize_email(...)`/`parse_email(...)` output; anything with upper case or
    surrounding spaces is rejected rather than normalized here (no second normalization path).
    """
    if not normalized_email:
        return False
    return _PATTERN.fullmatch(normalized_email) is not None
