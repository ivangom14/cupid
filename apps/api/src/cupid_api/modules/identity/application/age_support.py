"""Support correction of a declared birth date and of the age lock (Phase 15). CLI only.

Audited with actor and reason code, never dates. A corrected date under 18 disables the account
and revokes its sessions. The change is published to `core.account_changes` in the same
transaction so matching re-evaluates the age windows.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.account_changes import AccountChangeHub
from cupid_api.modules.identity import maintenance
from cupid_api.modules.identity.domain.age import ADULT_AGE, age_on, parse_plausible_birth_date
from cupid_api.modules.identity.domain.vocabulary import AccountStatus, AgeStatus
from cupid_api.modules.identity.infrastructure.repository import IdentityRepository

_ACTOR = re.compile(r"^[a-z0-9][a-z0-9._-]{1,39}$")


class CorrectionReason(StrEnum):
    SUPPORT_VERIFIED_ERROR = "support_verified_error"
    SUPPORT_VERIFIED_ADULT = "support_verified_adult"
    SUPPORT_VERIFIED_MINOR = "support_verified_minor"


class CorrectionError(Exception):
    """Operator-facing message without personal data."""


@dataclass(frozen=True, slots=True)
class CorrectionPlan:
    change_date: bool
    disable: bool
    unlock: bool

    def describe(self) -> str:
        steps = []
        if self.change_date:
            steps.append("corregir la fecha de nacimiento")
        if self.disable:
            steps.append("deshabilitar la cuenta y revocar sus sesiones (menor de 18)")
        if self.unlock:
            steps.append("quitar el bloqueo de la declaración de edad")
        return "; ".join(steps) or "nada que cambiar"


async def correct_birth_date(
    session: AsyncSession,
    changes: AccountChangeHub | None,
    account_id: uuid.UUID,
    *,
    birth_date_raw: str | None,
    reason: str,
    actor: str,
    unlock_age: bool,
    apply: bool,
    now: datetime,
) -> CorrectionPlan:
    """Validate and (with `apply`) execute in one committed transaction; otherwise dry run."""
    try:
        code = CorrectionReason(reason)
    except ValueError:
        options = ", ".join(r.value for r in CorrectionReason)
        raise CorrectionError(f"motivo desconocido (usa: {options})") from None
    if not _ACTOR.fullmatch(actor):
        raise CorrectionError("--actor: identificador corto en minúsculas, sin correos")
    repo = IdentityRepository(session)
    account = await repo.account(account_id, lock=True)
    if account is None or account.status == AccountStatus.DELETED:
        raise CorrectionError("la cuenta no existe o está eliminada")

    birth = None
    minor = False
    if birth_date_raw is not None:
        birth = parse_plausible_birth_date(birth_date_raw, now.date())
        minor = age_on(birth, now.date()) < ADULT_AGE
        if account.age_status == AgeStatus.UNDECLARED:
            if not unlock_age:
                raise CorrectionError(
                    "la cuenta no ha declarado edad: usa --unlock-age (sin --date)"
                )
            raise CorrectionError("sin edad declarada no se escribe una fecha: quita --date")
    elif not unlock_age:
        raise CorrectionError("indica --date o --unlock-age")
    if unlock_age and minor:
        raise CorrectionError("no se desbloquea la edad con una fecha de menor de 18")
    plan = CorrectionPlan(
        change_date=birth is not None and birth != account.birth_date,
        disable=minor and account.status == AccountStatus.ACTIVE,
        unlock=unlock_age and account.age_rejected_at is not None,
    )
    if not apply or not (plan.change_date or plan.disable or plan.unlock):
        await session.rollback()
        return plan

    if plan.change_date:
        account.birth_date = birth
        account.updated_at = now
    if minor:
        account.age_rejected_at = account.age_rejected_at or now
    if plan.unlock:
        account.age_rejected_at = None
        account.updated_at = now
    for changed, event in (
        (plan.change_date or plan.disable, "birth_date_corrected"),
        (plan.unlock, "age_unlocked"),
    ):
        if changed:
            repo.add_event(event, account.id, now, actor=actor, reason=code.value)
    await session.flush()
    if plan.disable:
        await maintenance.disable_in_transaction(session, account.id, now)
    if changes is not None:
        await changes.publish(session, account.id, "profile")
    await session.commit()
    return plan
