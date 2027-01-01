"""Wiring of the identity module's collaborators (held in `app.state.identity`)."""

from dataclasses import dataclass, field

from cupid_api.core.config import Settings
from cupid_api.modules.identity.application.crypto import SecretCodec
from cupid_api.modules.identity.application.lifecycle import (
    AccountLifecycleListener,
    CleanupProbe,
)
from cupid_api.modules.identity.application.ports import (
    BreachedPasswordChecker,
    Clock,
    EmailSender,
    OidcVerifier,
    PasswordHasher,
    RateLimiter,
    RegistrationGuard,
    SmsSender,
    TokenIssuer,
)
from cupid_api.modules.identity.domain.vocabulary import AuthProvider


@dataclass
class IdentityContainer:
    """Mutable on purpose: tests swap the clock, mail sender or OIDC verifiers."""

    settings: Settings
    clock: Clock
    hasher: PasswordHasher
    tokens: TokenIssuer
    email: EmailSender
    limiter: RateLimiter
    breached: BreachedPasswordChecker
    codec: SecretCodec
    # Phase 14B: SMS provider port (`None` = phone sign-in disabled on this server).
    sms: SmsSender | None = None
    oidc: dict[AuthProvider, OidcVerifier] = field(default_factory=dict)
    # Other modules' hooks (profiles, photos), registered at start-up (Phase 4).
    listeners: list[AccountLifecycleListener] = field(default_factory=list)
    # Phase 15: live «cleanup still pending?» checks used by the deletion receipt status.
    cleanup_probes: list[CleanupProbe] = field(default_factory=list)
    # Phase 13 (B-01): checks that may refuse a NEW account (safety's suspension-evasion guard).
    registration_guards: list[RegistrationGuard] = field(default_factory=list)

    def client_ids(self, provider: AuthProvider) -> list[str]:
        if provider == AuthProvider.APPLE:
            return list(self.settings.apple_client_ids)
        return list(self.settings.google_client_ids)

    def phone_enabled(self) -> bool:
        return self.sms is not None and self.settings.phone_auth_enabled

    def provider_enabled(self, provider: AuthProvider) -> bool:
        return bool(self.client_ids(provider)) and provider in self.oidc
