"""Public web account deletion (Phase 15, ADR 0036): a Google Play requirement.

A person who cannot (or no longer wants to) use the app proves the verified email or number with
a one-time code and the SAME deletion as the app runs. Anti-enumeration: asking for a code
answers 202 for every identifier, and wrong, expired and unknown codes give the same 400
`invalid_code`. Active, disabled and suspended accounts can all delete (right to erasure); the
suspension-evasion guard still applies. Test accounts never receive messages.
"""

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from cupid_api.modules.identity.application import rate_policy
from cupid_api.modules.identity.application.methods import SignInMethods
from cupid_api.modules.identity.application.service import IdentityService, _err
from cupid_api.modules.identity.application.views import DeletionOutcome, RequestInfo
from cupid_api.modules.identity.domain.email import normalize_email, try_parse_email
from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.phone import parse_phone
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode, DeletionChannel
from cupid_api.modules.identity.infrastructure import email_templates as tpl
from cupid_api.modules.identity.infrastructure import sms_templates
from cupid_api.modules.identity.infrastructure.models import (
    AccountModel,
    EmailChallengeModel,
    PhoneChallengeModel,
)

DELETE = "delete_account"
DAY = timedelta(days=1)


def _invalid_code() -> AuthError:
    return _err(400, AuthErrorCode.INVALID_CODE, "The code is invalid or has expired.")


class WebDeletion:
    def __init__(self, service: IdentityService) -> None:
        self.svc = service
        self.s = service.s
        self.c = service.c
        self.repo = service.repo

    # ------------------------------------------------------------------ request a code
    async def request_by_email(self, info: RequestInfo, email_raw: str) -> None:
        self.svc._throttle("deletion_request", info.ip, normalize_email(email_raw))
        email = try_parse_email(email_raw)
        account = await self.repo.account_by_email(email, lock=True) if email else None
        if (
            account is None
            or email is None
            or account.email_verified_at is None
            or account.is_test_account
            or not await self._email_budget_left(account.id)
        ):
            self.c.codec.dummy_code_digest(DELETE, "000000")
            await self.s.commit()
            return
        now = self.svc._now()
        minutes = self.c.settings.verification_code_ttl_minutes
        code = self.c.codec.new_code()
        await self.repo.supersede_challenges(account.id, DELETE, now)
        self.s.add(
            EmailChallengeModel(
                id=uuid.uuid4(),
                account_id=account.id,
                purpose=DELETE,
                code_hash=self.c.codec.code_digest(DELETE, account.id, code),
                created_at=now,
                expires_at=now + timedelta(minutes=minutes),
            )
        )
        await self.s.flush()
        self.svc.outbox.append(tpl.account_deletion_code(email, code, minutes))
        self.svc._event("deletion_code_requested", account.id)
        await self.s.commit()

    async def _email_budget_left(self, account_id: uuid.UUID) -> bool:
        now = self.svc._now()
        sent, latest = (
            await self.s.execute(
                select(func.count(), func.max(EmailChallengeModel.created_at)).where(
                    EmailChallengeModel.account_id == account_id,
                    EmailChallengeModel.purpose == DELETE,
                    EmailChallengeModel.created_at > now - DAY,
                )
            )
        ).one()
        cooldown = timedelta(seconds=rate_policy.DELETION_EMAIL_COOLDOWN_SECONDS)
        return sent < rate_policy.DELETION_EMAIL_DAILY_CAP and (
            latest is None or now - latest >= cooldown
        )

    async def request_by_phone(self, info: RequestInfo, phone_raw: str, region: str | None) -> None:
        cfg = self.c.settings
        e164 = parse_phone(phone_raw, region, cfg.sms_allowed_regions)
        self.svc._throttle("deletion_request", info.ip, e164)
        phone_hash = self.c.codec.phone_hash(e164)
        account = await self.repo.account_by_phone(e164, lock=True)
        # Budgets are silent: a 429 here would exist only for numbers with an account.
        if (
            account is None
            or account.is_test_account
            or not self.c.phone_enabled()
            or not await self._sms_budget_left(phone_hash)
        ):
            await self.s.commit()
            return
        now = self.svc._now()
        code = self.c.codec.new_code()
        await self.repo.supersede_phone_challenges(DELETE, phone_hash, account.id, now)
        try:
            async with self.s.begin_nested():
                self.s.add(
                    PhoneChallengeModel(
                        id=uuid.uuid4(),
                        purpose=DELETE,
                        phone_hash=phone_hash,
                        account_id=account.id,
                        code_hash=self.c.codec.phone_code_digest(DELETE, phone_hash, code),
                        created_at=now,
                        expires_at=now + timedelta(minutes=cfg.sms_code_ttl_minutes),
                    )
                )
                await self.s.flush()
        except IntegrityError:  # a concurrent request won the race: its code is on the way
            await self.s.commit()
            return
        self.svc.sms_outbox.append(
            sms_templates.account_deletion_code(
                e164, code, cfg.sms_code_ttl_minutes, cfg.sms_sender_name
            )
        )
        self.svc._event("deletion_code_requested", account.id)
        await self.s.commit()

    async def _sms_budget_left(self, phone_hash: bytes) -> bool:
        cfg = self.c.settings
        now = self.svc._now()
        sent, latest = await self.repo.phone_sends_since(phone_hash, now - DAY, deletion=True)
        if latest is not None and (now - latest).total_seconds() < cfg.sms_resend_seconds:
            return False
        if sent >= cfg.sms_per_number_daily:
            return False
        return await self.repo.phone_sends_total_since(now - DAY) < cfg.sms_daily_cap

    # ------------------------------------------------------------------ confirm
    async def confirm_by_email(
        self, info: RequestInfo, email_raw: str, code: str
    ) -> DeletionOutcome:
        self.svc._throttle("deletion_confirm", info.ip, normalize_email(email_raw))
        email = try_parse_email(email_raw)
        account = await self.repo.account_by_email(email, lock=True) if email else None
        if account is not None and account.email_verified_at is None:
            account = None
        try:
            await self.svc._check_code(account, DELETE, code, ip=info.ip)
        except AuthError:
            raise _invalid_code() from None
        assert account is not None  # noqa: S101 - _check_code raised otherwise
        return await self._erase(account)

    async def confirm_by_phone(
        self, info: RequestInfo, phone_raw: str, region: str | None, code: str
    ) -> DeletionOutcome:
        e164 = parse_phone(phone_raw, region, self.c.settings.sms_allowed_regions)
        self.svc._throttle("deletion_confirm", info.ip, e164)
        phone_hash = self.c.codec.phone_hash(e164)
        account = await self.repo.account_by_phone(e164, lock=True)
        try:
            await SignInMethods(self.svc)._check_phone_code(
                DELETE, phone_hash, account.id if account else None, code
            )
        except AuthError:
            raise _invalid_code() from None
        assert account is not None  # noqa: S101 - no challenge exists without an account
        return await self._erase(account)

    async def _erase(self, account: AccountModel) -> DeletionOutcome:
        # The challenge itself disappears with the account's secrets: the code cannot be reused.
        return await self.svc._erase_account(account, self.svc._now(), DeletionChannel.WEB)
