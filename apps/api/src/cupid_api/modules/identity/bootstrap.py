"""Builds the identity container from settings (the only place that picks concrete adapters)."""

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.application.crypto import SecretCodec
from cupid_api.modules.identity.application.ports import (
    BreachedPasswordChecker,
    Clock,
    EmailSender,
    SmsSender,
)
from cupid_api.modules.identity.domain.vocabulary import AuthProvider
from cupid_api.modules.identity.infrastructure.breached import (
    HibpRangeChecker,
    NullBreachedPasswordChecker,
)
from cupid_api.modules.identity.infrastructure.clock import SystemClock
from cupid_api.modules.identity.infrastructure.email_senders import (
    ConsoleEmailSender,
    MemoryEmailSender,
    SmtpEmailSender,
    SuppressingEmailSender,
)
from cupid_api.modules.identity.infrastructure.hasher import Argon2PasswordHasher
from cupid_api.modules.identity.infrastructure.oidc import (
    APPLE_ISSUERS,
    APPLE_JWKS_URL,
    GOOGLE_ISSUERS,
    GOOGLE_JWKS_URL,
    JwksOidcVerifier,
)
from cupid_api.modules.identity.infrastructure.rate_limiter import InMemoryRateLimiter
from cupid_api.modules.identity.infrastructure.sms_senders import (
    FileSmsSender,
    MemorySmsSender,
    TwilioSmsSender,
)
from cupid_api.modules.identity.infrastructure.tokens import JwtTokenIssuer


def build_email_sender(settings: Settings) -> EmailSender:
    """Concrete sender, always wrapped so that controlled test addresses never get mail."""
    inner: EmailSender
    if settings.email_backend == "memory":
        inner = MemoryEmailSender()
    elif settings.email_backend == "console":
        inner = ConsoleEmailSender()
    else:
        inner = SmtpEmailSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            sender=settings.email_from,
            username=settings.smtp_username,
            password=settings.smtp_password.get_secret_value() if settings.smtp_password else None,
            starttls=settings.smtp_starttls,
            use_ssl=settings.smtp_ssl,
            timeout=settings.smtp_timeout_seconds,
            reply_to=settings.email_reply_to,
            max_attempts=settings.email_max_attempts,
            retry_base_seconds=settings.email_retry_base_seconds,
        )
    return SuppressingEmailSender(inner)


def build_sms_sender(settings: Settings) -> SmsSender | None:
    """Phase 14B: the configured SMS adapter, or None when phone sign-in is disabled."""
    if settings.sms_provider == "memory":
        return MemorySmsSender()
    if settings.sms_provider == "file":
        return FileSmsSender(settings.sms_file_dir)
    if settings.sms_provider == "twilio":
        token = settings.twilio_auth_token
        assert settings.twilio_account_sid and token  # noqa: S101 - the settings guard ensures it
        return TwilioSmsSender(
            account_sid=settings.twilio_account_sid,
            auth_token=token.get_secret_value(),
            from_number=settings.twilio_from_number,
            messaging_service_sid=settings.twilio_messaging_service_sid,
            timeout=settings.twilio_timeout_seconds,
        )
    return None


def build_identity_container(settings: Settings, clock: Clock | None = None) -> IdentityContainer:
    clock = clock or SystemClock()
    secret = settings.auth_token_secret.get_secret_value().encode()
    breached: BreachedPasswordChecker = (
        HibpRangeChecker()
        if settings.breached_password_check_enabled
        else NullBreachedPasswordChecker()
    )
    return IdentityContainer(
        settings=settings,
        clock=clock,
        hasher=Argon2PasswordHasher(
            time_cost=settings.password_hash_time_cost,
            memory_cost_kib=settings.password_hash_memory_cost_kib,
            parallelism=settings.password_hash_parallelism,
        ),
        tokens=JwtTokenIssuer(
            secret=secret,
            issuer=settings.auth_issuer,
            audience=settings.auth_audience,
            ttl_seconds=settings.access_token_ttl_seconds,
        ),
        email=build_email_sender(settings),
        sms=build_sms_sender(settings),
        limiter=InMemoryRateLimiter(enabled=settings.rate_limit_enabled),
        breached=breached,
        codec=SecretCodec(secret),
        oidc={
            AuthProvider.APPLE: JwksOidcVerifier(
                issuers=APPLE_ISSUERS, jwks_url=APPLE_JWKS_URL, clock=clock
            ),
            AuthProvider.GOOGLE: JwksOidcVerifier(
                issuers=GOOGLE_ISSUERS, jwks_url=GOOGLE_JWKS_URL, clock=clock
            ),
        },
    )
