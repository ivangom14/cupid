"""Identity use cases. Each public method is one transaction (commit before returning).

Conventions: expected failures raise `AuthError`; state that must survive a failure (attempt
counters, revocations after reuse detection) is committed *before* raising. Emails are queued in
`self.outbox` and sent by the HTTP layer only after the commit (background task).
"""

import logging
import uuid
from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.application.facts import oidc_identifier
from cupid_api.modules.identity.application.history import (
    decode_history_cursor,
    encode_history_cursor,
)
from cupid_api.modules.identity.application.lifecycle import cleanup_pending
from cupid_api.modules.identity.application.ports import (
    AccessClaims,
    OidcClaims,
    OidcVerificationError,
    OutboundEmail,
    OutboundSms,
)
from cupid_api.modules.identity.application.rate_policy import (
    CODE_FAILURE_ACCOUNT_CAP,
    CODE_FAILURE_CAP,
    PAIR_POLICIES,
    POLICIES,
)
from cupid_api.modules.identity.application.views import (
    AccountSnapshot,
    ConsentChange,
    ConsentHistoryEntry,
    ConsentSnapshot,
    DeletionOutcome,
    DeletionState,
    IdentitySnapshot,
    IssuedSession,
    NonceIssued,
    OidcRequest,
    RequestInfo,
    SessionSnapshot,
)
from cupid_api.modules.identity.domain import documents
from cupid_api.modules.identity.domain.age import parse_birth_date
from cupid_api.modules.identity.domain.email import (
    mask_email,
    normalize_email,
    parse_email,
    try_parse_email,
)
from cupid_api.modules.identity.domain.errors import (
    AuthError,
    invalid_credentials,
    invalid_or_expired_code,
    rate_limited,
)
from cupid_api.modules.identity.domain.passwords import normalize_password, validate_password
from cupid_api.modules.identity.domain.phone import mask_phone
from cupid_api.modules.identity.domain.requirements import compute_requirements
from cupid_api.modules.identity.domain.test_accounts import is_test_account_email
from cupid_api.modules.identity.domain.vocabulary import (
    AccountStatus,
    AgeStatus,
    AuthErrorCode,
    AuthProvider,
    ClientType,
    ConsentContext,
    ConsentKind,
    ConsentStatus,
    DeletionChannel,
    DeletionStatus,
)
from cupid_api.modules.identity.infrastructure import email_templates as tpl
from cupid_api.modules.identity.infrastructure.models import (
    AccountDeletionReceiptModel,
    AccountModel,
    AuthIdentityModel,
    AuthRefreshTokenModel,
    AuthSessionModel,
    ConsentRecordModel,
    EmailChallengeModel,
    OidcNonceModel,
    PasswordCredentialModel,
)
from cupid_api.modules.identity.infrastructure.repository import IdentityRepository

logger = logging.getLogger("cupid_api.identity")

VERIFY = "verify_email"
RESET = "reset_password"
NONCE_TTL = timedelta(minutes=10)
REAUTH_WINDOW = timedelta(minutes=10)


class AuthenticatedAccount:
    """The caller of an authenticated request (account row + its live session)."""

    def __init__(self, account: AccountModel, session: AuthSessionModel) -> None:
        self.account = account
        self.session = session


def _err(status: int, code: AuthErrorCode, detail: str) -> AuthError:
    return AuthError(status, code, detail)


class IdentityService:
    def __init__(self, session: AsyncSession, container: IdentityContainer) -> None:
        self.s = session
        self.c = container
        self.repo = IdentityRepository(session)
        self.outbox: list[OutboundEmail] = []
        # Phase 14B: SMS to send after the commit (same rule as emails: persist, then notify).
        self.sms_outbox: list[OutboundSms] = []

    # ------------------------------------------------------------------ helpers
    def _now(self) -> datetime:
        return self.c.clock.now()

    def drain_outbox(self) -> list[OutboundEmail]:
        """Messages to send after the commit. Controlled test addresses never get mail (ADR 0032):
        filtered here, centrally, whatever flow queued them (the sender wrapper is a 2nd line)."""
        messages, self.outbox = self.outbox, []
        kept = [m for m in messages if not is_test_account_email(m.to)]
        if len(kept) != len(messages):
            logger.info("email suppressed", extra={"reason": "test_account"})
        return kept

    def drain_sms(self) -> list[OutboundSms]:
        messages, self.sms_outbox = self.sms_outbox, []
        return messages

    async def _sign_in_method_count(self, account: AccountModel) -> int:
        """Usable ways to sign in: email+password (only with a verified email), the verified phone
        and each linked Apple/Google identity (ADR 0033). Never let it drop to zero."""
        count = len(await self.repo.identities(account.id))
        if account.phone is not None:
            count += 1
        if account.email_verified_at is not None and await self.repo.credential(account.id):
            count += 1
        return count

    async def _is_disposable_unverified(self, account: AccountModel) -> bool:
        """An account whose email nobody proved and that has no other way in (no verified phone,
        no Apple/Google identity): taking its address over loses nothing anyone owned."""
        return (
            account.email_verified_at is None
            and account.phone is None
            and not await self.repo.identities(account.id)
        )

    def _test_account_refused(self, account: AccountModel) -> bool:
        """A controlled test account where they are disabled (production) never signs in."""
        return account.is_test_account and not self.c.settings.test_accounts_allowed

    def _throttle(self, scope: str, ip: str | None, subject: str | None) -> None:
        by_ip, by_subject = POLICIES[scope]
        now = self._now()
        retry: int | None = None
        if ip is not None:
            retry = self.c.limiter.hit(f"{scope}:ip:{ip}", by_ip.limit, by_ip.window_seconds, now)
        if retry is None and by_subject is not None and subject is not None:
            key = f"{scope}:s:{self.c.codec.rate_key(subject)}"
            retry = self.c.limiter.hit(key, by_subject.limit, by_subject.window_seconds, now)
        pair = PAIR_POLICIES.get(scope)
        if retry is None and pair is not None and ip is not None and subject is not None:
            key = f"{scope}:p:{self.c.codec.rate_key(subject)}:{ip}"
            retry = self.c.limiter.hit(key, pair.limit, pair.window_seconds, now)
        if retry is not None:
            raise rate_limited(retry)

    async def _sign_up_refused(self, identifiers: list[tuple[str, str]]) -> bool:
        """B-01: True if a registered guard refuses a new account for these identifiers. Logged
        and recorded without the email, the identifier or any digest (no enumeration either:
        callers answer exactly as for an accepted sign-up where the protocol allows it)."""
        now = self._now()
        for guard in self.c.registration_guards:
            if await guard.refuses(self.s, identifiers, now):
                self._event("register_refused", None)
                logger.info("sign-up refused by a registration guard")
                return True
        return False

    def _event(self, event_type: str, account_id: uuid.UUID | None, **details: str | int) -> None:
        self.repo.add_event(event_type, account_id, self._now(), **details)

    async def _check_password_policy(self, password: str, email: str | None) -> str:
        """Validate and return the NFKC-normalized password to hash."""
        validate_password(password, email)
        normalized = normalize_password(password)
        if await self.c.breached.is_breached(normalized):
            raise _err(422, AuthErrorCode.PASSWORD_TOO_COMMON, "That password is too common.")
        return normalized

    async def _set_password(self, account_id: uuid.UUID, password_hash: str) -> None:
        now = self._now()
        credential = await self.repo.credential(account_id)
        if credential is None:
            self.s.add(
                PasswordCredentialModel(
                    account_id=account_id,
                    password_hash=password_hash,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            credential.password_hash = password_hash
            credential.updated_at = now

    async def _issue_challenge(
        self, account: AccountModel, purpose: str, minutes: int, email: str
    ) -> None:
        now = self._now()
        code = self.c.codec.new_code()
        await self.repo.supersede_challenges(account.id, purpose, now)
        self.s.add(
            EmailChallengeModel(
                id=uuid.uuid4(),
                account_id=account.id,
                purpose=purpose,
                code_hash=self.c.codec.code_digest(purpose, account.id, code),
                created_at=now,
                expires_at=now + timedelta(minutes=minutes),
            )
        )
        await self.s.flush()
        make = tpl.verification_code if purpose == VERIFY else tpl.password_reset_code
        self.outbox.append(make(email, code, minutes))

    async def _check_code(
        self,
        account: AccountModel | None,
        purpose: str,
        code: str,
        *,
        ip: str | None,
        also: bool = True,
    ) -> EmailChallengeModel:
        """Validate a one-time code. Failed attempts are committed; success returns the challenge
        (the caller consumes it inside its own transaction)."""
        now = self._now()
        clean = code.strip().replace(" ", "").replace("-", "")
        if account is None:
            self.c.codec.dummy_code_digest(purpose, clean)
            raise invalid_or_expired_code()
        digest = self.c.codec.code_digest(purpose, account.id, clean)
        # B-02: failures are budgeted per source (an HMAC of the IP, never the IP itself).
        source = self.c.codec.rate_key(f"code-src:{ip}")[:16] if ip else "-"
        window = timedelta(seconds=CODE_FAILURE_CAP.window_seconds)
        mine, total = await self.repo.failed_code_window(account.id, purpose, now - window, source)
        if mine >= CODE_FAILURE_CAP.limit or total >= CODE_FAILURE_ACCOUNT_CAP.limit:
            # Budget spent: refuse *silently*. A 429 here would exist only for real accounts
            # (unknown mailboxes never accumulate failures), i.e. an existence oracle.
            raise invalid_or_expired_code()
        challenge = await self.repo.active_challenge(account.id, purpose, lock=True)
        if (
            challenge is None
            or challenge.expires_at <= now
            or challenge.attempts >= self.c.settings.code_max_attempts
        ):
            raise invalid_or_expired_code()
        if not (self.c.codec.equal(digest, challenge.code_hash) and also):
            challenge.attempts += 1
            self._event(
                "code_failed",
                account.id,
                purpose=purpose,
                attempts=challenge.attempts,
                src=source,
            )
            await self.s.commit()
            raise invalid_or_expired_code()
        return challenge

    # ------------------------------------------------------------------ views
    async def snapshot(self, account: AccountModel) -> AccountSnapshot:
        credential = await self.repo.credential(account.id)
        identities = await self.repo.identities(account.id)
        records = await self.repo.latest_consents(account.id)
        consents: list[ConsentSnapshot] = []
        accepted_current: set[ConsentKind] = set()
        for rec in records:
            kind = ConsentKind(rec.kind)
            doc = documents.BY_KIND[kind]
            is_current = rec.version == doc.version
            if rec.status == ConsentStatus.ACCEPTED and is_current:
                accepted_current.add(kind)
            consents.append(
                ConsentSnapshot(
                    kind=kind,
                    version=rec.version,
                    status=ConsentStatus(rec.status),
                    recorded_at=rec.recorded_at,
                    required=doc.required,
                    current=is_current,
                )
            )
        consents.sort(key=lambda c: [d.kind for d in documents.DOCUMENTS].index(c.kind))
        age_status = AgeStatus(account.age_status)
        return AccountSnapshot(
            id=account.id,
            email=account.email,
            email_verified=account.email_verified_at is not None,
            status=AccountStatus(account.status),
            age_status=age_status,
            birth_date=account.birth_date,
            requirements=compute_requirements(
                has_email=account.email is not None,
                email_verified=account.email_verified_at is not None,
                age_status=age_status,
                current_accepted=accepted_current,
            ),
            consents=consents,
            has_password=credential is not None,
            identities=[
                IdentitySnapshot(AuthProvider(i.provider), i.email_hint, i.created_at)
                for i in identities
            ],
            created_at=account.created_at,
            age_declaration_locked=account.age_rejected_at is not None,
            phone_hint=mask_phone(account.phone) if account.phone else None,
            phone_linked_at=account.phone_verified_at,
        )

    async def _record_consents(
        self,
        account_id: uuid.UUID,
        items: dict[ConsentKind, str],
        status: ConsentStatus,
        context: ConsentContext = ConsentContext.SYSTEM,
    ) -> None:
        """Append records, skipping ones that would not change the current state."""
        now = self._now()
        latest = {r.kind: r for r in await self.repo.latest_consents(account_id)}
        for kind, version in items.items():
            previous = latest.get(kind.value)
            if previous and previous.version == version and previous.status == status:
                continue
            self.s.add(
                ConsentRecordModel(
                    account_id=account_id,
                    kind=kind.value,
                    version=version,
                    status=status.value,
                    recorded_at=now,
                    context=context.value,
                )
            )
        await self.s.flush()

    async def consent_history(
        self, account_id: uuid.UUID, cursor: str | None, limit: int
    ) -> tuple[list[ConsentHistoryEntry], str | None]:
        """The caller's own consent records, newest first (the account comes from the token)."""
        before = decode_history_cursor(cursor)
        rows = await self.repo.consent_history(account_id, before, limit + 1)
        entries = [
            ConsentHistoryEntry(
                kind=ConsentKind(r.kind),
                version=r.version,
                status=ConsentStatus(r.status),
                recorded_at=r.recorded_at,
                context=ConsentContext(r.context) if r.context else None,
            )
            for r in rows[:limit]
        ]
        more = len(rows) > limit
        return entries, encode_history_cursor(rows[limit - 1].id) if more else None

    # ------------------------------------------------------------------ sessions
    async def _open_session(self, account: AccountModel, info: RequestInfo) -> IssuedSession:
        now = self._now()
        cfg = self.c.settings
        session_id = uuid.uuid4()
        absolute = now + timedelta(days=cfg.refresh_absolute_days)
        self.s.add(
            AuthSessionModel(
                id=session_id,
                account_id=account.id,
                client_type=info.client_type.value,
                device_label=info.device_label,
                created_at=now,
                last_seen_at=now,
                absolute_expires_at=absolute,
            )
        )
        await self.s.flush()
        raw, expires = self._new_refresh_token(session_id, now, absolute)
        await self.s.flush()
        access, access_exp = self.c.tokens.issue(account.id, session_id, now)
        return IssuedSession(
            session_id=session_id,
            access_token=access,
            access_token_expires_at=access_exp,
            refresh_token=raw,
            refresh_token_expires_at=expires,
            account=await self.snapshot(account),
        )

    def _new_refresh_token(
        self, session_id: uuid.UUID, now: datetime, absolute: datetime
    ) -> tuple[str, datetime]:
        raw = self.c.codec.new_refresh_token()
        expires = min(now + timedelta(days=self.c.settings.refresh_idle_days), absolute)
        self.s.add(
            AuthRefreshTokenModel(
                id=uuid.uuid4(),
                session_id=session_id,
                token_hash=self.c.codec.token_hash(raw),
                created_at=now,
                expires_at=expires,
            )
        )
        return raw, expires

    async def authenticate(self, access_token: str) -> AuthenticatedAccount:
        now = self._now()
        claims: AccessClaims = self.c.tokens.verify(access_token, now)
        row = await self.repo.session_with_account(claims.session_id)
        if row is None or row[0].account_id != claims.account_id:
            raise _err(401, AuthErrorCode.NOT_AUTHENTICATED, "Authentication required.")
        session, account = row
        if (
            session.revoked_at is not None
            or session.absolute_expires_at <= now
            or account.status != AccountStatus.ACTIVE
            or self._test_account_refused(account)
        ):
            raise _err(401, AuthErrorCode.SESSION_REVOKED, "The session is no longer valid.")
        return AuthenticatedAccount(account, session)

    # ------------------------------------------------------------------ public flows
    async def register(
        self,
        info: RequestInfo,
        email_raw: str,
        password: str,
        accepted: list[tuple[ConsentKind, str]],
    ) -> None:
        self._throttle("register", info.ip, normalize_email(email_raw))
        email = parse_email(email_raw)
        if is_test_account_email(email):
            # A fixed public rule (not an existence oracle): controlled test accounts are created
            # only by the authorised CLI, never by a public sign-up (ADR 0032).
            raise _err(422, AuthErrorCode.EMAIL_RESERVED, "This address cannot be registered.")
        normalized = await self._check_password_policy(password, email)
        to_record = documents.check_signup_acceptance(accepted)
        # Always hash (even if the email is taken) so timing does not reveal existence.
        password_hash = await self.c.hasher.hash(normalized)

        account = await self.repo.account_by_email(email, lock=True)
        if account is None and await self._sign_up_refused([("email", email)]):
            # Same answer as an accepted sign-up (202, no body) and no email: nothing reveals that
            # this address is bound to a suspension in force (B-01).
            await self.s.commit()
            return
        if account is None:
            try:
                async with self.s.begin_nested():
                    now = self._now()
                    account = AccountModel(
                        id=uuid.uuid4(), email=email, created_at=now, updated_at=now
                    )
                    self.s.add(account)
                    await self.s.flush()
            except IntegrityError:
                account = await self.repo.account_by_email(email, lock=True)
            else:
                await self._set_password(account.id, password_hash)
                await self._record_consents(
                    account.id, to_record, ConsentStatus.ACCEPTED, ConsentContext.SIGN_UP
                )
                await self._issue_challenge(
                    account, VERIFY, self.c.settings.verification_code_ttl_minutes, email
                )
                self._event("register", account.id)
                await self.s.commit()
                return
        if account is None:  # vanished between the conflict and the re-read: retry as a new flow
            raise _err(409, AuthErrorCode.INVALID_REQUEST, "Please retry.")
        if account.email_verified_at is not None or account.status != AccountStatus.ACTIVE:
            # The email already has an owner: tell *them*, change nothing.
            self.outbox.append(tpl.already_registered(email))
            self._event("register_existing", account.id)
        else:
            # Never verified: nobody proved ownership, so the newest registration wins.
            await self._set_password(account.id, password_hash)
            await self.repo.revoke_sessions(account.id, "reregistered", self._now())
            await self._record_consents(
                account.id, to_record, ConsentStatus.ACCEPTED, ConsentContext.SIGN_UP
            )
            await self._issue_challenge(
                account, VERIFY, self.c.settings.verification_code_ttl_minutes, email
            )
            self._event("register_replaced_unverified", account.id)
        await self.s.commit()

    async def verify_email(
        self, info: RequestInfo, email_raw: str, code: str, password: str
    ) -> IssuedSession:
        self._throttle("verify", info.ip, normalize_email(email_raw))
        email = try_parse_email(email_raw)
        account = await self.repo.account_by_email(email, lock=True) if email else None
        credential = await self.repo.credential(account.id) if account else None
        # Argon2 always runs (also when the code is wrong): homogeneous timing. The verifier must
        # prove the mailbox (code) AND the current password; a re-registration in between makes
        # the victim's verification fail instead of handing the account to the other party.
        password_ok = await self.c.hasher.verify(
            credential.password_hash if credential else self.c.hasher.dummy_hash,
            normalize_password(password),
        )
        challenge = await self._check_code(
            account, VERIFY, code, ip=info.ip, also=password_ok and credential is not None
        )
        assert account is not None  # noqa: S101 - _check_code raised otherwise
        if account.status != AccountStatus.ACTIVE:
            raise _err(403, AuthErrorCode.ACCOUNT_DISABLED, "The account is disabled.")
        now = self._now()
        challenge.consumed_at = now
        if account.email_verified_at is None:
            account.email_verified_at = now
            account.updated_at = now
        # Nothing opened before the proof of ownership may survive it.
        await self.repo.revoke_sessions(account.id, "email_verified", now)
        issued = await self._open_session(account, info)
        self._event("email_verified", account.id)
        await self.s.commit()
        return issued

    async def resend_verification(self, info: RequestInfo, email_raw: str) -> None:
        self._throttle("resend", info.ip, normalize_email(email_raw))
        email = try_parse_email(email_raw)
        account = await self.repo.account_by_email(email, lock=True) if email else None
        if (
            account is not None
            and email is not None
            and account.email_verified_at is None
            and account.status == AccountStatus.ACTIVE
            and not is_test_account_email(email)
        ):
            await self._issue_challenge(
                account, VERIFY, self.c.settings.verification_code_ttl_minutes, email
            )
        else:
            self.c.codec.dummy_code_digest(VERIFY, "000000")
        await self.s.commit()

    async def login(self, info: RequestInfo, email_raw: str, password: str) -> IssuedSession:
        self._throttle("login", info.ip, normalize_email(email_raw))
        email = try_parse_email(email_raw)
        account = await self.repo.account_by_email(email) if email else None
        credential = await self.repo.credential(account.id) if account else None
        normalized = normalize_password(password)
        # One Argon2 verification on every path (unknown email / no password / wrong password).
        hash_to_check = credential.password_hash if credential else self.c.hasher.dummy_hash
        ok = await self.c.hasher.verify(hash_to_check, normalized)
        if account is None or credential is None or not ok:
            if account is not None:
                self._event("login_failed", account.id)
                await self.s.commit()
            raise invalid_credentials()
        if account.status != AccountStatus.ACTIVE or self._test_account_refused(account):
            raise _err(403, AuthErrorCode.ACCOUNT_DISABLED, "The account is disabled.")
        if account.email_verified_at is None:
            raise _err(
                403,
                AuthErrorCode.EMAIL_NOT_VERIFIED,
                "Verify your email before signing in.",
            )
        if self.c.hasher.needs_rehash(credential.password_hash):
            await self._set_password(account.id, await self.c.hasher.hash(normalized))
        issued = await self._open_session(account, info)
        self._event("login", account.id)
        await self.s.commit()
        return issued

    async def refresh(self, info: RequestInfo, raw_token: str | None) -> IssuedSession:
        self._throttle("refresh", info.ip, None)
        invalid = AuthError(
            401,
            AuthErrorCode.INVALID_REFRESH_TOKEN,
            "The refresh token is not valid.",
            clear_refresh_cookie=True,
        )
        if not raw_token:
            raise invalid
        token_hash = self.c.codec.token_hash(raw_token)
        found = await self.repo.refresh_token(token_hash)
        if found is None:
            raise invalid
        # Serialize every rotation of this session; then re-read the token under the lock.
        session = await self.repo.session(found.session_id, lock=True)
        token = await self.repo.refresh_token(token_hash, fresh=True)
        if session is None or token is None:
            raise invalid
        now = self._now()
        cfg = self.c.settings
        revoked = AuthError(
            401,
            AuthErrorCode.SESSION_REVOKED,
            "The session was revoked.",
            clear_refresh_cookie=True,
        )
        if session.revoked_at is not None:
            raise revoked
        account = await self.repo.account(session.account_id)
        if account is None or account.status == AccountStatus.DELETED:
            raise revoked
        if account.status != AccountStatus.ACTIVE or self._test_account_refused(account):
            await self.repo.revoke_sessions(account.id, "account_disabled", now)
            await self.s.commit()
            raise AuthError(
                403,
                AuthErrorCode.ACCOUNT_DISABLED,
                "The account is disabled.",
                clear_refresh_cookie=True,
            )
        idle_limit = session.last_seen_at + timedelta(days=cfg.refresh_idle_days)
        if now >= session.absolute_expires_at or now >= idle_limit or token.expires_at <= now:
            await self.repo.revoke_sessions(account.id, "expired", now, only_session=session.id)
            await self.s.commit()
            raise AuthError(
                401,
                AuthErrorCode.SESSION_EXPIRED,
                "The session has expired.",
                clear_refresh_cookie=True,
            )
        if token.used_at is not None:
            if now - token.used_at <= timedelta(seconds=cfg.refresh_grace_seconds):
                # A concurrent request just rotated this token: not an attack, retry shortly.
                raise _err(
                    409, AuthErrorCode.REFRESH_CONFLICT, "The token was just rotated; retry."
                )
            await self.repo.revoke_sessions(
                account.id, "reuse_detected", now, only_session=session.id
            )
            self._event("refresh_reuse_detected", account.id)
            await self.s.commit()
            raise revoked
        token.used_at = now
        session.last_seen_at = now
        raw, expires = self._new_refresh_token(session.id, now, session.absolute_expires_at)
        await self.s.flush()
        access, access_exp = self.c.tokens.issue(account.id, session.id, now)
        issued = IssuedSession(
            session_id=session.id,
            access_token=access,
            access_token_expires_at=access_exp,
            refresh_token=raw,
            refresh_token_expires_at=expires,
            account=await self.snapshot(account),
        )
        await self.s.commit()
        return issued

    async def logout(self, raw_token: str | None, session_id: uuid.UUID | None) -> None:
        """Idempotent: unknown / already revoked tokens are not an error."""
        now = self._now()
        targets: set[uuid.UUID] = set()
        if session_id is not None:
            targets.add(session_id)
        if raw_token:
            token = await self.repo.refresh_token(self.c.codec.token_hash(raw_token))
            if token is not None:
                targets.add(token.session_id)
        for sid in targets:
            session = await self.repo.session(sid)
            if session is not None:
                revoked = await self.repo.revoke_sessions(
                    session.account_id, "logout", now, only_session=sid
                )
                if revoked:
                    self._event("logout", session.account_id)
        await self.s.commit()

    async def forgot_password(self, info: RequestInfo, email_raw: str) -> None:
        self._throttle("forgot", info.ip, normalize_email(email_raw))
        email = try_parse_email(email_raw)
        account = await self.repo.account_by_email(email, lock=True) if email else None
        if (
            account is not None
            and email is not None
            and account.status == AccountStatus.ACTIVE
            and not is_test_account_email(email)
        ):
            # Controlled test accounts: no code at all (it could never be delivered); their
            # password is managed with `make test-account-password` (ADR 0032).
            await self._issue_challenge(
                account, RESET, self.c.settings.reset_code_ttl_minutes, email
            )
            self._event("password_reset_requested", account.id)
        else:
            self.c.codec.dummy_code_digest(RESET, "000000")
        await self.s.commit()

    async def reset_password(
        self, info: RequestInfo, email_raw: str, code: str, new_password: str
    ) -> None:
        self._throttle("reset", info.ip, normalize_email(email_raw))
        email = try_parse_email(email_raw)
        # Policy first: a weak password must not burn the code or reveal anything.
        normalized = await self._check_password_policy(new_password, email)
        password_hash = await self.c.hasher.hash(normalized)
        account = await self.repo.account_by_email(email, lock=True) if email else None
        challenge = await self._check_code(account, RESET, code, ip=info.ip)
        assert account is not None  # noqa: S101
        if account.status != AccountStatus.ACTIVE:
            raise invalid_or_expired_code()
        now = self._now()
        challenge.consumed_at = now
        await self._set_password(account.id, password_hash)
        if account.email_verified_at is None:
            # The mailbox owner just proved ownership of an account somebody else may have
            # squatted: what that party accepted does not speak for the owner, so the documents
            # must be accepted again (withdrawn records keep the evidence trail).
            accepted = {
                ConsentKind(r.kind): r.version
                for r in await self.repo.latest_consents(account.id)
                if r.status == ConsentStatus.ACCEPTED
            }
            await self._record_consents(
                account.id, accepted, ConsentStatus.WITHDRAWN, ConsentContext.PASSWORD_RESET
            )
            account.email_verified_at = now
        # Codes issued before the proof (e.g. a pending verification code) die with it.
        await self.repo.supersede_challenges(account.id, VERIFY, now)
        account.updated_at = now
        await self.repo.revoke_sessions(account.id, "password_reset", now)
        self._event("password_reset", account.id)
        if email:
            self.outbox.append(tpl.password_changed(email))
        await self.s.commit()

    # ------------------------------------------------------------------ OIDC
    async def create_nonce(self, info: RequestInfo) -> NonceIssued:
        self._throttle("nonce", info.ip, None)
        now = self._now()
        nonce = self.c.codec.new_nonce()
        self.s.add(
            OidcNonceModel(
                id=uuid.uuid4(),
                nonce_hash=self.c.codec.token_hash(nonce),
                created_at=now,
                expires_at=now + NONCE_TTL,
            )
        )
        await self.s.commit()
        return NonceIssued(nonce, now + NONCE_TTL)

    def _provider_enabled(self, provider: AuthProvider) -> None:
        if not self.c.provider_enabled(provider):
            raise _err(404, AuthErrorCode.PROVIDER_DISABLED, "This sign-in method is not enabled.")

    async def _verify_oidc(self, provider: AuthProvider, req: OidcRequest) -> OidcClaims:
        """Verify signature/claims and that the nonce is known, open and matches the token."""
        invalid = _err(401, AuthErrorCode.INVALID_PROVIDER_TOKEN, "The provider token is invalid.")
        verifier = self.c.oidc[provider]
        try:
            claims = await verifier.verify(req.id_token, self.c.client_ids(provider))
        except OidcVerificationError:
            raise invalid from None
        # Providers (or their SDKs) put either the raw nonce or its SHA-256 hex in the token.
        expected = {req.nonce, self.c.codec.token_hash(req.nonce).hex()}
        if claims.nonce is None or not any(
            self.c.codec.equal_text(claims.nonce, e) for e in expected
        ):
            raise invalid
        if not await self.repo.nonce_is_open(self.c.codec.token_hash(req.nonce), self._now()):
            raise invalid
        return claims

    async def _consume_nonce(self, nonce: str) -> None:
        if not await self.repo.consume_nonce(self.c.codec.token_hash(nonce), self._now()):
            raise _err(401, AuthErrorCode.INVALID_PROVIDER_TOKEN, "The provider token is invalid.")

    async def oidc_sign_in(
        self, info: RequestInfo, provider: AuthProvider, req: OidcRequest
    ) -> IssuedSession:
        self._throttle("oidc", info.ip, None)
        self._provider_enabled(provider)
        claims = await self._verify_oidc(provider, req)
        identity = await self.repo.identity_by_subject(provider.value, claims.subject)
        if identity is not None:
            account = await self.repo.account(identity.account_id)
            if account is None or account.status == AccountStatus.DELETED:
                raise _err(401, AuthErrorCode.INVALID_PROVIDER_TOKEN, "Invalid provider token.")
            if account.status != AccountStatus.ACTIVE or self._test_account_refused(account):
                raise _err(403, AuthErrorCode.ACCOUNT_DISABLED, "The account is disabled.")
            await self._consume_nonce(req.nonce)
            issued = await self._open_session(account, info)
            self._event("oidc_login", account.id, provider=provider.value)
            await self.s.commit()
            return issued

        # New identity: never auto-link by email. Check the cheap things first (no state change).
        email = claims.email if claims.email_verified else None
        if email is not None and is_test_account_email(normalize_email(email)):
            raise _err(422, AuthErrorCode.EMAIL_RESERVED, "This address cannot be registered.")
        if email is not None:
            existing = await self.repo.account_by_email(email, lock=True)
            if existing is not None and existing.email_verified_at is not None:
                raise _err(
                    409,
                    AuthErrorCode.LINK_REQUIRED,
                    "An account with this email exists: sign in and link explicitly.",
                )
        to_record = documents.check_signup_acceptance(list(req.accepted_documents))
        identifiers = [("oidc", oidc_identifier(provider.value, claims.subject))]
        if email is not None:
            identifiers.append(("email", normalize_email(email)))
        if await self._sign_up_refused(identifiers):
            # Only the holder of a valid provider token for this identity sees this answer.
            await self.s.commit()
            raise _err(403, AuthErrorCode.ACCOUNT_DISABLED, "The account is disabled.")
        await self._consume_nonce(req.nonce)
        try:
            async with self.s.begin_nested():
                if email is not None:
                    stale = await self.repo.account_by_email(email, lock=True)
                    if stale is not None and not await self._is_disposable_unverified(stale):
                        # Phase 14B: it has another proven method (e.g. a phone): never delete
                        # it, never merge. The owner links Apple/Google from that account.
                        raise _err(
                            409,
                            AuthErrorCode.LINK_REQUIRED,
                            "An account already uses this email. Sign in and link this provider.",
                        )
                    if stale is not None:  # never verified: nobody owned it, the provider does
                        self._event("unverified_account_replaced", None)
                        await self.s.delete(stale)
                        await self.s.flush()
                now = self._now()
                account = AccountModel(
                    id=uuid.uuid4(),
                    email=email,
                    email_verified_at=now if email else None,
                    created_at=now,
                    updated_at=now,
                )
                self.s.add(account)
                await self.s.flush()
                self.s.add(
                    AuthIdentityModel(
                        id=uuid.uuid4(),
                        account_id=account.id,
                        provider=provider.value,
                        subject=claims.subject,
                        email_hint=mask_email(email) if email else None,
                        created_at=now,
                    )
                )
                await self.s.flush()
        except IntegrityError:
            await self.s.rollback()
            raise _err(
                409,
                AuthErrorCode.LINK_REQUIRED,
                "An account with this identity or email already exists.",
            ) from None
        await self._record_consents(
            account.id, to_record, ConsentStatus.ACCEPTED, ConsentContext.SIGN_UP
        )
        issued = await self._open_session(account, info)
        self._event("oidc_register", account.id, provider=provider.value)
        await self.s.commit()
        return issued

    async def link_identity(
        self, auth: AuthenticatedAccount, provider: AuthProvider, req: OidcRequest
    ) -> AccountSnapshot:
        self._provider_enabled(provider)
        claims = await self._verify_oidc(provider, req)
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        in_use = _err(409, AuthErrorCode.IDENTITY_IN_USE, "This identity is already linked.")
        existing = await self.repo.identity_by_subject(provider.value, claims.subject)
        if existing is not None:
            if existing.account_id != account.id:
                raise in_use
            await self._consume_nonce(req.nonce)
            await self.s.commit()
            return await self.snapshot(account)  # idempotent
        if await self.repo.identity_of(account.id, provider.value) is not None:
            raise in_use  # a different identity of this provider is already linked
        await self._consume_nonce(req.nonce)
        email = claims.email if claims.email_verified else None
        try:
            async with self.s.begin_nested():
                self.s.add(
                    AuthIdentityModel(
                        id=uuid.uuid4(),
                        account_id=account.id,
                        provider=provider.value,
                        subject=claims.subject,
                        email_hint=mask_email(email) if email else None,
                        created_at=self._now(),
                    )
                )
                await self.s.flush()
        except IntegrityError:
            raise in_use from None
        self._event("identity_linked", account.id, provider=provider.value)
        await self.s.commit()
        return await self.snapshot(account)

    async def unlink_identity(
        self, auth: AuthenticatedAccount, provider: AuthProvider
    ) -> AccountSnapshot:
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        identity = await self.repo.identity_of(account.id, provider.value)
        if identity is None:
            raise _err(404, AuthErrorCode.NOT_FOUND, "That identity is not linked.")
        if await self._sign_in_method_count(account) <= 1:
            raise _err(
                409,
                AuthErrorCode.LAST_SIGN_IN_METHOD,
                "You cannot remove your only sign-in method.",
            )
        await self.s.delete(identity)
        self._event("identity_unlinked", account.id, provider=provider.value)
        await self.s.commit()
        return await self.snapshot(account)

    # ------------------------------------------------------------------ account
    async def request_email_verification(self, auth: AuthenticatedAccount) -> None:
        self._throttle("account_verification", None, str(auth.account.id))
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        if account.email is not None and account.email_verified_at is None:
            await self._issue_challenge(
                account, VERIFY, self.c.settings.verification_code_ttl_minutes, account.email
            )
        await self.s.commit()

    async def declare_age(
        self, auth: AuthenticatedAccount, birth_date_raw: str, confirms_adult: bool
    ) -> AccountSnapshot:
        now = self._now()
        today: date = now.date()  # server UTC date: the device clock is irrelevant
        # Under the row lock: a concurrent request cannot slip in before the age lock is set.
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        if account.age_rejected_at is not None:
            raise _err(
                403,
                AuthErrorCode.AGE_DECLARATION_LOCKED,
                "The age declaration is locked. Contact support.",
            )
        if not confirms_adult:
            raise _err(
                422, AuthErrorCode.ADULT_CONFIRMATION_REQUIRED, "Confirm that you are 18 or older."
            )
        try:
            birth = parse_birth_date(birth_date_raw, today)
        except AuthError as exc:
            if exc.code == AuthErrorCode.UNDERAGE:
                # Persisted although the request fails: no retry with another date (Phase 15).
                account.age_rejected_at = now
                account.updated_at = now
                self._event("age_rejected", account.id, reason="underage")
                await self.s.commit()
            raise
        if account.age_status != AgeStatus.UNDECLARED:
            if account.birth_date != birth:
                raise _err(
                    409,
                    AuthErrorCode.BIRTH_DATE_LOCKED,
                    "The birth date was already declared and can only be corrected by support.",
                )
        else:
            account.birth_date = birth
            account.age_status = AgeStatus.DECLARED.value
            account.age_declared_at = now
            account.updated_at = now
            self._event("age_declared", account.id)
        await self._record_consents(
            account.id,
            {
                ConsentKind.ADULT_DECLARATION: documents.BY_KIND[
                    ConsentKind.ADULT_DECLARATION
                ].version
            },
            ConsentStatus.ACCEPTED,
        )
        await self.s.commit()
        return await self.snapshot(account)

    async def update_consents(
        self, auth: AuthenticatedAccount, changes: list[ConsentChange]
    ) -> AccountSnapshot:
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        documents.check_versions([(c.kind, c.version) for c in changes])
        final: dict[ConsentKind, ConsentChange] = {c.kind: c for c in changes}
        for change in final.values():
            doc = documents.BY_KIND[change.kind]
            if doc.required and not change.granted:
                raise _err(
                    409,
                    AuthErrorCode.CONSENT_REQUIRED_FOR_SERVICE,
                    "This document is required to provide the service.",
                )
            if (
                change.kind == ConsentKind.ADULT_DECLARATION
                and account.age_status == AgeStatus.UNDECLARED
            ):
                raise _err(
                    422,
                    AuthErrorCode.ADULT_CONFIRMATION_REQUIRED,
                    "Declare your birth date first.",
                )
        granted = {k: c.version for k, c in final.items() if c.granted}
        withdrawn = {k: c.version for k, c in final.items() if not c.granted}
        context = ConsentContext.ACCOUNT_SETTINGS
        await self._record_consents(account.id, granted, ConsentStatus.ACCEPTED, context)
        await self._record_consents(account.id, withdrawn, ConsentStatus.WITHDRAWN, context)
        await self.s.flush()
        now = self._now()
        for change in final.values():
            for listener in self.c.listeners:
                await listener.on_consent_changed(
                    self.s, account.id, change.kind, change.granted, now
                )
        self._event("consents_updated", account.id)
        await self.s.commit()
        return await self.snapshot(account)

    async def change_password(
        self, auth: AuthenticatedAccount, current_password: str, new_password: str
    ) -> None:
        self._throttle("account_password", None, str(auth.account.id))
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        credential = await self.repo.credential(account.id)
        if credential is None:
            raise _err(409, AuthErrorCode.NO_PASSWORD_CREDENTIAL, "The account has no password.")
        if not await self.c.hasher.verify(
            credential.password_hash, normalize_password(current_password)
        ):
            self._event("password_change_failed", account.id)
            await self.s.commit()
            raise invalid_credentials()
        normalized = await self._check_password_policy(new_password, account.email)
        await self._set_password(account.id, await self.c.hasher.hash(normalized))
        now = self._now()
        account.updated_at = now
        await self.repo.revoke_sessions(
            account.id, "password_change", now, except_session=auth.session.id
        )
        self._event("password_changed", account.id)
        if account.email:
            self.outbox.append(tpl.password_changed(account.email))
        await self.s.commit()

    async def list_sessions(self, auth: AuthenticatedAccount) -> list[SessionSnapshot]:
        now = self._now()
        idle = timedelta(days=self.c.settings.refresh_idle_days)
        rows = await self.repo.active_sessions(auth.account.id, now)
        return [
            SessionSnapshot(
                id=r.id,
                current=r.id == auth.session.id,
                client_type=ClientType(r.client_type),
                device_label=r.device_label,
                created_at=r.created_at,
                last_seen_at=r.last_seen_at,
            )
            for r in rows
            if r.last_seen_at + idle > now
        ]

    async def revoke_session(self, auth: AuthenticatedAccount, session_id: uuid.UUID) -> None:
        revoked = await self.repo.revoke_sessions(
            auth.account.id, "revoked_by_user", self._now(), only_session=session_id
        )
        if not revoked:  # not found, not yours, or already revoked: indistinguishable (no BOLA)
            raise _err(404, AuthErrorCode.NOT_FOUND, "Session not found.")
        self._event("session_revoked", auth.account.id)
        await self.s.commit()

    async def revoke_other_sessions(self, auth: AuthenticatedAccount) -> None:
        await self.repo.revoke_sessions(
            auth.account.id, "revoked_by_user", self._now(), except_session=auth.session.id
        )
        self._event("sessions_revoked_others", auth.account.id)
        await self.s.commit()

    async def delete_account(
        self, auth: AuthenticatedAccount, password: str | None
    ) -> DeletionOutcome:
        """Delete the account from the app (password, or a recent sign-in without one)."""
        self._throttle("account_deletion", None, str(auth.account.id))
        now = self._now()
        account = await self.repo.account(auth.account.id, lock=True)
        assert account is not None  # noqa: S101
        credential = await self.repo.credential(account.id)
        if credential is not None:
            ok = password is not None and await self.c.hasher.verify(
                credential.password_hash, normalize_password(password)
            )
            if not ok:
                self._event("deletion_failed", account.id)
                await self.s.commit()
                raise invalid_credentials()
        elif now - auth.session.created_at > REAUTH_WINDOW:
            raise _err(
                403,
                AuthErrorCode.REAUTHENTICATION_REQUIRED,
                "Sign in again before deleting the account.",
            )
        return await self._erase_account(account, now, DeletionChannel.APP)

    async def _erase_account(
        self, account: AccountModel, now: datetime, channel: DeletionChannel
    ) -> DeletionOutcome:
        """The one deletion used by the app and the public web page. The caller holds the row
        lock and has already authorised it. Commits."""
        former_email = account.email
        # Other modules erase/tombstone their data in this same transaction (Phase 4).
        for listener in self.c.listeners:
            await listener.on_account_deleted(self.s, account.id, now)
        await self.repo.revoke_sessions(account.id, "account_deleted", now)
        await self.repo.delete_account_secrets(account.id)
        account.email = None
        account.birth_date = None
        account.email_verified_at = None
        account.phone = None
        account.phone_verified_at = None
        account.status = AccountStatus.DELETED.value
        account.deleted_at = now
        account.updated_at = now
        self._event("account_deleted", account.id, channel=channel.value)
        # Receipt: only the hash is stored; the token is shown once and never logged.
        token = self.c.codec.new_receipt_token()
        self.s.add(
            AccountDeletionReceiptModel(
                id=uuid.uuid4(),
                account_id=account.id,
                token_hash=self.c.codec.token_hash(token),
                channel=channel.value,
                created_at=now,
                expires_at=now + timedelta(days=self.c.settings.deletion_receipt_days),
            )
        )
        if former_email:
            self.outbox.append(tpl.account_deleted(former_email))
        await self.s.commit()
        pending = False
        for listener in self.c.listeners:
            pending = await listener.after_account_deleted(self.s, account.id) or pending
        return DeletionOutcome(receipt_token=token, storage_pending=pending)

    async def deletion_status(self, info: RequestInfo, receipt_token: str) -> DeletionState:
        """Look a receipt up; whether cleanup is pending is computed live."""
        self._throttle("deletion_status", info.ip, None)
        receipt = await self.repo.deletion_receipt(
            self.c.codec.token_hash(receipt_token), self._now()
        )
        if receipt is None:
            raise _err(404, AuthErrorCode.NOT_FOUND, "Receipt not found.")
        pending = await cleanup_pending(self.c.cleanup_probes, self.s, receipt.account_id)
        return DeletionState(
            status=DeletionStatus.STORAGE_PENDING if pending else DeletionStatus.COMPLETED,
            deleted_at=receipt.created_at,
        )
