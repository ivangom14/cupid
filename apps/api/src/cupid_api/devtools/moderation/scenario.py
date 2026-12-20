"""Moderation scenario for manual validation (Phase 8, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.moderation.scenario setup|clean [--yes] [--dataset escenario]

Thin wrapper: `setup` runs `seed` (scenarios A-E on top of the Phase 7 scenario, which must exist:
`make connections-scenario`) and `clean` runs `clean`. Roles are NEVER granted here: use
`make admin-grant ID=<accountId> ROLE=moderator`.
"""

import sys

from cupid_api.devtools.moderation import clean, seed


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] not in ("setup", "clean"):
        sys.stderr.write("uso: scenario setup|clean [--yes] [--dataset NAME]\n")
        return 2
    command, rest = args[0], args[1:]
    return seed.main(rest) if command == "setup" else clean.main(rest)


if __name__ == "__main__":
    sys.exit(main())
