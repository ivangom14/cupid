"""Phone sign-in and linking of sign-in methods (Phase 14B, ADR 0033).

Same conventions as `IdentityService` (one transaction per public method, expected failures as
`AuthError`, state that must survive a failure committed before raising, messages sent only after
the commit). This class composes an `IdentityService` to reuse its helpers (throttling, events,
sessions, consents, the registration guard and the last-method rule).

Anti-enumeration: asking for an SMS code answers the same for every number; whether a number has
an account is only learnt by whoever proves the number with a valid code. Linking never merges
accounts: a method that belongs to someone else is refused (409) after the proof of possession.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError

from cupid_api.modules.identity.application.rate_policy import PHONE_CODE_FAILURE_CAP
from cupid_api.modules.identity.application.service import (
    REAUTH_WINDOW,
    AuthenticatedAccount,
    IdentityService,
    _err,
)
from cupid_api.modules.identity.application.views import (
    AccountSnapshot,
    IssuedSession,
    PhoneCodeIssued,
    RequestInfo,
)
from cupid_api.modules.identity.domain import documents
from cupid_api.modules.identity.domain.email import normalize_email, parse_email
from cupid_api.modules.identity.domain.errors import (
    AuthError,
    invalid_credentials,
    invalid_or_expired_code,
    rate_limited,
)
from cupid_api.modules.identity.domain.passwords import normalize_password
from cupid_api.modules.identity.domain.phone import parse_phone
from cupid_api.modules.identity.domain.test_accounts import is_test_account_email
from cupid_api.modules.identity.domain.vocabulary import (
    AccountStatus,
    AuthErrorCode,
    ConsentContext,
    ConsentKind,
    ConsentStatus,
)
from cupid_api.modules.identity.infrastructure import email_templates as tpl
from cupid_api.modules.identity.infrastructure import sms_templates
from cupid_api.modules.identity.infrastructure.models import (
    AccountModel,
    EmailChallengeModel,
    PhoneChallengeModel,
)

SIGN_IN = "sign_in"
LINK = "link"
ADD_EMAIL = "add_email"
DAY = timedelta(days=1)


class SignInMethods:
    def __init__(self, service: IdentityService) -> None:
        self.svc = service
        self.s = service.s
        self.c = service.c
        self.repo = service.repo

    # ------------------------------------------------------------------ helpers
    def _enabled(self) -> None:
        if not self.c.phone_enabled():
            raise _err(404, AuthErrorCode.PROVIDER_DISABLED, "This sign-in method is not enabled.")

    def _parse(self, raw: str, region: str | None) -> str:
        return parse_phone(raw, region, self.c.settings.sms_allowed_regions)

    async def _check_send_budget(self, phone_hash: bytes, now: datetime) -> None:
        """Persistent caps (survive restarts): resend cooldown and daily caps per number and for
        the whole service. Same answer for every number (no state is revealed)."""
        cfg = self.c.settings
        sent, latest = await self.repo.phone_sends_since(phone_hash, now - DAY)
        if latest is not None:
            wait = cfg.sms_resend_seconds - int((now - latest).total_seconds())
            if wait > 0:
                raise rate_limited(wait)
        if sent >= cfg.sms_per_number_daily:
            raise rate_limited(3600)
        if await self.repo.phone_sends_total_since(now - DAY) >= cfg.sms_daily_cap:
            raise rate_limited(3600)

    async def _issue_phone_code(
        self, purpose: str, e164: str, phone_hash: bytes, account_id: uuid.UUID | None
    ) -> PhoneCodeIssued:
        now = self.svc._now()
        cfg = self.c.settings
        await self._check_send_budget(phone_hash, now)
        code = self.c.codec.new_code()
        await self.repo.supersede_phone_challenges(purpose, phone_hash, account_id, now)
        try:
            async with self.s.begin_nested():
                self.s.add(
                    PhoneChallengeModel(
                        id=uuid.uuid4(),
                        purpose=purpose,
                        phone_hash=phone_hash,
                        account_id=account_id,
                        code_hash=self.c.codec.phone_code_digest(purpose, phone_hash, code),
                        created_at=now,
                        expires_at=now + timedelta(minutes=cfg.sms_code_ttl_minutes),
                    )
                )
                await self.s.flush()
        except IntegrityError:  # a concurrent request for the same number won the race
            raise rate_limited(cfg.sms_resend_seconds) from None
        self.svc.sms_outbox.append(
            sms_templates.phone_code(e164, code, cfg.sms_code_ttl_minutes, cfg.sms_sender_name)
        )
        return PhoneCodeIssued(
            resend_after_seconds=cfg.sms_resend_seconds,
            expires_in_seconds=cfg.sms_code_ttl_minutes * 60,
        )

    async def _check_phone_code(
        self, purpose: str, phone_hash: bytes, account_id: uuid.UUID | None, code: str
    ) -> PhoneChallengeModel:
        """Validate a one-time SMS code; failed attempts are committed before raising."""
        now = self.svc._now()
        clean = code.strip().replace(" ", "").replace("-", "")
        digest = self.c.codec.phone_code_digest(purpose, phone_hash, clean)
        window = timedelta(seconds=PHONE_CODE_FAILURE_CAP.window_seconds)
        failures = await self.repo.phone_failures_since(
            phone_hash, now - window, deletion=purpose == "delete_account"
        )
        if failures >= PHONE_CODE_FAILURE_CAP.limit:
            raise invalid_or_expired_code()  # silent: a 429 would hint that codes were requested
        challenge = await self.repo.active_phone_challenge(
            purpose, phone_hash, account_id, lock=True
        )
        if (
            challenge is None
            or challenge.expires_at <= now
            or challenge.attempts >= self.c.settings.code_max_attempts
        ):
            raise invalid_or_expired_code()
        # A code for another number counts as a wrong code (no free guesses on the link flow).
        if not (
            self.c.codec.equal(digest, challenge.code_hash)
            and self.c.codec.equal(phone_hash, challenge.phone_hash)
        ):
            challenge.attempts += 1
            self.svc._event(
                "phone_code_failed", account_id, purpose=purpose, attempts=challenge.attempts
            )
            await self.s.commit()
            raise invalid_or_expired_code()
        return challenge

    # ------------------------------------------------------------------ public: sign in / up
    async def request_phone_code(
        self, info: RequestInfo, phone_raw: str, region: str | None
    ) -> PhoneCodeIssued:
        self._enabled()
        e164 = self._parse(phone_raw, region)
        self.svc._throttle("phone_code", info.ip, e164)
        phone_hash = self.c.codec.phone_hash(e164)
        # Whether the number has an account does not matter here: one flow signs in or signs up.
        issued = await self._issue_phone_code(SIGN_IN, e164, phone_hash, None)
        await self.s.commit()
        return issued

    async def verify_phone(
        self,
        info: RequestInfo,
        phone_raw: str,
        region: str | None,
        code: str,
        accepted: list[tuple[ConsentKind, str]],
    ) -> IssuedSession:
        self._enabled()
        e164 = self._parse(phone_raw, region)
        self.svc._throttle("phone_verify", info.ip, e164)
        phone_hash = self.c.codec.phone_hash(e164)
        challenge = await self._check_phone_code(SIGN_IN, phone_hash, None, code)
        now = self.svc._now()
        account = await self.repo.account_by_phone(e164, lock=True)
        if account is not None:
            if account.status != AccountStatus.ACTIVE or self.svc._test_account_refused(account):
                raise _err(403, AuthErrorCode.ACCOUNT_DISABLED, "The account is disabled.")
            challenge.consumed_at = now
            issued = await self.svc._open_session(account, info)
            self.svc._event("phone_login", account.id)
            await self.s.commit()
            return issued

        # New account. Missing documents: 422 WITHOUT consuming the code (the app asks for them
        # and retries with the same code). Only the holder of the number sees this answer.
        to_record = documents.check_signup_acceptance(accepted)
        if await self.svc._sign_up_refused([("phone", e164)]):
            await self.s.commit()
            raise _err(403, AuthErrorCode.ACCOUNT_DISABLED, "The account is disabled.")
        try:
            async with self.s.begin_nested():
                account = AccountModel(
                    id=uuid.uuid4(),
                    email=None,
                    phone=e164,
                    phone_verified_at=now,
                    created_at=now,
                    updated_at=now,
                )
                self.s.add(account)
                await self.s.flush()
        except IntegrityError:  # created concurrently with the same number: sign in again
            raise _err(409, AuthErrorCode.INVALID_REQUEST, "Please retry.") from None
        challenge.consumed_at = now
        await self.svc._record_consents(
            account.id, to_record, ConsentStatus.ACCEPTED, ConsentContext.SIGN_UP
        )
        issued = await self.svc._open_session(account, info)
        self.svc._event("phone_register", account.id)
        await self.s.commit()
        return issued

    # ------------------------------------------------------------------ account: phone
    async def request_link_phone_code(
        self, auth: AuthenticatedAccount, phone_raw: str, region: str | None
    ) -> PhoneCodeIssued:
        self._enabled()
        self.svc._throttle("account_phone_code", None, str(auth.account.id))
        e164 = self._parse(phone_raw, region)
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        phone_hash = self.c.codec.phone_hash(e164)
        cfg = self.c.settings
        if account.is_test_account or account.phone == e164:
            # Controlled test accounts never receive messages (ADR 0032); linking the number the
            # account already has is a no-op. Same answer either way.
            await self.s.commit()
            return PhoneCodeIssued(cfg.sms_resend_seconds, cfg.sms_code_ttl_minutes * 60)
        # Sent even if the number belongs to another account: refusing here would reveal it.
        issued = await self._issue_phone_code(LINK, e164, phone_hash, account.id)
        await self.s.commit()
        return issued

    async def link_phone(
        self, auth: AuthenticatedAccount, phone_raw: str, region: str | None, code: str
    ) -> AccountSnapshot:
        self._enabled()
        self.svc._throttle("account_phone", None, str(auth.account.id))
        e164 = self._parse(phone_raw, region)
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        phone_hash = self.c.codec.phone_hash(e164)
        challenge = await self._check_phone_code(LINK, phone_hash, account.id, code)
        now = self.svc._now()
        challenge.consumed_at = now
        owner = await self.repo.account_by_phone(e164, lock=True)
        in_use = _err(409, AuthErrorCode.PHONE_IN_USE, "This number belongs to another account.")
        if owner is not None and owner.id != account.id:
            # Proven but owned by someone else: never merge, never move it. Burn the code.
            self.svc._event("phone_link_conflict", account.id)
            await self.s.commit()
            raise in_use
        replaced = account.phone is not None and account.phone != e164
        try:
            async with self.s.begin_nested():
                account.phone = e164
                account.phone_verified_at = now
                account.updated_at = now
                await self.s.flush()
        except IntegrityError:
            raise in_use from None
        self.svc._event("phone_changed" if replaced else "phone_linked", account.id)
        await self.s.commit()
        return await self.svc.snapshot(account)

    async def unlink_phone(self, auth: AuthenticatedAccount) -> AccountSnapshot:
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        if account.phone is None:
            raise _err(404, AuthErrorCode.NOT_FOUND, "There is no number to remove.")
        if await self.svc._sign_in_method_count(account) <= 1:
            raise _err(
                409,
                AuthErrorCode.LAST_SIGN_IN_METHOD,
                "You cannot remove your only sign-in method.",
            )
        now = self.svc._now()
        account.phone = None
        account.phone_verified_at = None
        account.updated_at = now
        await self.repo.supersede_phone_challenges(LINK, b"", account.id, now)
        self.svc._event("phone_unlinked", account.id)
        await self.s.commit()
        return await self.svc.snapshot(account)

    # ------------------------------------------------------------------ account: email + password
    async def request_add_email_code(self, auth: AuthenticatedAccount, email_raw: str) -> None:
        self.svc._throttle("account_email_code", None, str(auth.account.id))
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        if account.email is not None and account.email_verified_at is not None:
            raise _err(409, AuthErrorCode.EMAIL_ALREADY_SET, "The account already has an email.")
        email = parse_email(email_raw)
        if is_test_account_email(email):
            raise _err(422, AuthErrorCode.EMAIL_RESERVED, "This address cannot be registered.")
        now = self.svc._now()
        minutes = self.c.settings.verification_code_ttl_minutes
        await self.repo.supersede_challenges(account.id, ADD_EMAIL, now)
        owner = await self.repo.account_by_email(email)
        if (
            owner is not None
            and owner.id != account.id
            and not await self.svc._is_disposable_unverified(owner)
        ):
            # The address has an owner: tell *them* (no code), answer as usual (no enumeration).
            self.svc.outbox.append(tpl.already_registered(email))
            self.svc._event("add_email_existing", account.id)
            await self.s.commit()
            return
        code = self.c.codec.new_code()
        self.s.add(
            EmailChallengeModel(
                id=uuid.uuid4(),
                account_id=account.id,
                purpose=ADD_EMAIL,
                code_hash=self.c.codec.code_digest(ADD_EMAIL, account.id, code),
                created_at=now,
                expires_at=now + timedelta(minutes=minutes),
                target_email=email,
            )
        )
        await self.s.flush()
        self.svc.outbox.append(tpl.verification_code(email, code, minutes))
        self.svc._event("add_email_requested", account.id)
        await self.s.commit()

    async def add_email(
        self, auth: AuthenticatedAccount, email_raw: str, code: str, password: str | None
    ) -> AccountSnapshot:
        self.svc._throttle("account_email", None, str(auth.account.id))
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        if account.email is not None and account.email_verified_at is not None:
            raise _err(409, AuthErrorCode.EMAIL_ALREADY_SET, "The account already has an email.")
        email = normalize_email(email_raw)
        credential = await self.repo.credential(account.id)
        password_hash: str | None = None
        if credential is None:
            # Email sign-in is email + password: an account without one must create it now.
            # Checked before the code so a weak/missing password never burns it.
            if not password:
                raise _err(422, AuthErrorCode.PASSWORD_REQUIRED, "Choose a password.")
            normalized = await self.svc._check_password_policy(password, email)
            password_hash = await self.c.hasher.hash(normalized)
        pending = await self.repo.active_challenge(account.id, ADD_EMAIL)
        same_target = pending is not None and pending.target_email == email
        challenge = await self.svc._check_code(account, ADD_EMAIL, code, ip=None, also=same_target)
        now = self.svc._now()
        challenge.consumed_at = now
        owner = await self.repo.account_by_email(email, lock=True)
        in_use = _err(409, AuthErrorCode.EMAIL_IN_USE, "This email belongs to another account.")
        if owner is not None and owner.id != account.id:
            if not await self.svc._is_disposable_unverified(owner):
                self.svc._event("add_email_conflict", account.id)
                await self.s.commit()
                raise in_use
            # Never verified and no other method: nobody owned it; whoever proved it takes it.
            self.svc._event("unverified_account_replaced", None)
            await self.s.delete(owner)
            await self.s.flush()
        try:
            async with self.s.begin_nested():
                account.email = email
                account.email_verified_at = now
                account.updated_at = now
                await self.s.flush()
        except IntegrityError:
            raise in_use from None
        if password_hash is not None:
            await self.svc._set_password(account.id, password_hash)
        self.svc._event("email_linked", account.id)
        await self.s.commit()
        return await self.svc.snapshot(account)

    async def set_password(self, auth: AuthenticatedAccount, new_password: str) -> AccountSnapshot:
        """Create the first password of an account whose email is already verified (e.g. it came
        from Apple/Google). No old password exists to prove, so a recent sign-in is required."""
        self.svc._throttle("account_password", None, str(auth.account.id))
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        if await self.repo.credential(account.id) is not None:
            raise _err(409, AuthErrorCode.INVALID_REQUEST, "The account already has a password.")
        if account.email is None or account.email_verified_at is None:
            raise _err(
                409, AuthErrorCode.EMAIL_NOT_VERIFIED, "Add and verify an email address first."
            )
        now = self.svc._now()
        if now - auth.session.created_at > REAUTH_WINDOW:
            raise _err(
                403,
                AuthErrorCode.REAUTHENTICATION_REQUIRED,
                "Sign in again before creating a password.",
            )
        normalized = await self.svc._check_password_policy(new_password, account.email)
        await self.svc._set_password(account.id, await self.c.hasher.hash(normalized))
        account.updated_at = now
        self.svc._event("password_created", account.id)
        self.svc.outbox.append(tpl.password_changed(account.email))
        await self.s.commit()
        return await self.svc.snapshot(account)

    async def remove_password(
        self, auth: AuthenticatedAccount, current_password: str
    ) -> AccountSnapshot:
        self.svc._throttle("account_password", None, str(auth.account.id))
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        credential = await self.repo.credential(account.id)
        if credential is None:
            raise _err(409, AuthErrorCode.NO_PASSWORD_CREDENTIAL, "The account has no password.")
        if not await self.c.hasher.verify(
            credential.password_hash, normalize_password(current_password)
        ):
            self.svc._event("password_change_failed", account.id)
            await self.s.commit()
            raise invalid_credentials()
        # The password only counts as a method when the email is verified: what must remain is
        # every *other* method, and there has to be at least one.
        counted = 1 if account.email_verified_at is not None else 0
        if await self.svc._sign_in_method_count(account) - counted < 1:
            raise _err(
                409,
                AuthErrorCode.LAST_SIGN_IN_METHOD,
                "You cannot remove your only sign-in method.",
            )
        await self.s.delete(credential)
        account.updated_at = self.svc._now()
        self.svc._event("password_removed", account.id)
        await self.s.commit()
        return await self.svc.snapshot(account)


__all__ = ["AuthError", "SignInMethods"]
