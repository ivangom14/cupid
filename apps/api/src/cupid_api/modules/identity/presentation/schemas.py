"""HTTP contracts of the identity module (source of truth for `contracts/openapi.json`).

Auth flows live under `/api/v1/auth/*` (public, rate limited) and account management under
`/api/v1/account/*` (Bearer access token). Error bodies are RFC 9457 problems with a stable
machine-readable `code` (see `AuthErrorCode`); clients map codes to user-facing text and never
show `detail`.
"""

from datetime import date, datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from cupid_api.core.schemas import ApiModel
from cupid_api.modules.identity.domain.vocabulary import (
    AccountRequirement,
    AccountStatus,
    AgeStatus,
    AuthErrorCode,
    AuthProvider,
    ClientType,
    ConsentContext,
    ConsentKind,
    ConsentStatus,
    DeletionStatus,
)

__all__ = [
    "AccountRequirement",
    "AccountStatus",
    "AgeStatus",
    "AuthErrorCode",
    "AuthProvider",
    "ClientType",
    "ConsentContext",
    "ConsentKind",
    "ConsentStatus",
    "DeletionStatus",
]


class AuthProblem(ApiModel):
    """RFC 9457 problem returned by identity endpoints."""

    type: str
    title: str
    status: int
    detail: str
    instance: str
    request_id: str | None
    code: AuthErrorCode
    retry_after_seconds: int | None = None


# ------------------------------------------------------------------------------ documents
class LegalDocument(ApiModel):
    kind: ConsentKind
    version: str
    title: str
    summary: str
    required: bool
    """True: needed to provide the service. False: optional, separate, revocable consent."""
    provisional: bool
    """True while the text is a development placeholder pending legal review."""
    url: str | None = None
    """Relative path of the public full text (null when there is none)."""


class PublicContacts(ApiModel):
    """Phase 15: public contact channels; null while the owner has not configured them."""

    safety_email: str | None
    privacy_email: str | None
    child_safety_email: str | None
    support_url: str | None


class ConsentHistoryItem(ApiModel):
    kind: ConsentKind
    version: str
    status: ConsentStatus
    recorded_at: datetime
    context: ConsentContext | None
    """Where it happened (null for records made before this was stored)."""


class ConsentHistory(ApiModel):
    items: list[ConsentHistoryItem]
    """Newest first."""
    next_cursor: str | None = None


class LegalDocuments(ApiModel):
    documents: list[LegalDocument]


class DocumentAcceptance(ApiModel):
    kind: ConsentKind
    version: str = Field(min_length=1, max_length=40)


# ------------------------------------------------------------------------------ account
class ConsentState(ApiModel):
    kind: ConsentKind
    version: str
    status: ConsentStatus
    recorded_at: datetime
    required: bool
    current: bool
    """False when a newer required version exists and must be accepted again."""


class LinkedIdentity(ApiModel):
    provider: AuthProvider
    email_hint: str | None
    """Masked provider email (e.g. `a***@privaterelay.appleid.com`)."""
    linked_at: datetime


class LinkedPhone(ApiModel):
    """Phase 14B: the verified number, masked for display (`+34 ••• ••• 678`)."""

    hint: str
    linked_at: datetime


class SignInMethods(ApiModel):
    password: bool
    """The account has a password (it signs in with email + password once the email is verified)."""
    identities: list[LinkedIdentity]
    phone: LinkedPhone | None = None


class Account(ApiModel):
    """The authenticated account (private: only returned to its owner)."""

    id: UUID
    email: str | None
    email_verified: bool
    status: AccountStatus
    age_status: AgeStatus
    birth_date: date | None
    requirements: list[AccountRequirement]
    """Empty = full access. Pending items restrict access to account management only."""
    consents: list[ConsentState]
    methods: SignInMethods
    created_at: datetime
    age_declaration_locked: bool = False
    """An under-18 date was declared: no further declaration is possible (support only)."""


class AuthTokens(ApiModel):
    token_type: Literal["Bearer"] = "Bearer"
    access_token: str
    access_token_expires_at: datetime
    refresh_token: str | None
    """Native clients only. Web clients receive it as an HttpOnly cookie (null here)."""
    refresh_token_expires_at: datetime


class AuthResult(ApiModel):
    tokens: AuthTokens
    account: Account


class Accepted(ApiModel):
    """Generic 202 answer (identical whether or not the email exists)."""

    status: Literal["accepted"] = "accepted"


class AuthProviders(ApiModel):
    email_password: bool
    apple: bool
    google: bool
    phone: bool = False
    """Phase 14B: sign-in with a mobile number and an SMS code (needs an SMS provider)."""
    phone_regions: list[str] = Field(default_factory=list)
    """ISO 3166-1 alpha-2 regions whose mobile numbers are accepted (empty when disabled)."""


class PhoneCodeSent(ApiModel):
    """Phase 14B: identical answer whether or not the number has an account."""

    status: Literal["sent"] = "sent"
    resend_after_seconds: int
    expires_in_seconds: int


# ------------------------------------------------------------------------------ requests
EmailField = Field(min_length=3, max_length=320)
PasswordField = Field(min_length=1, max_length=1024)
CodeField = Field(min_length=4, max_length=12)


class RegisterRequest(ApiModel):
    email: str = EmailField
    password: str = PasswordField
    accepted_documents: list[DocumentAcceptance] = Field(max_length=10)


class LoginRequest(ApiModel):
    email: str = EmailField
    password: str = PasswordField


class EmailRequest(ApiModel):
    email: str = EmailField


class VerifyEmailRequest(ApiModel):
    email: str = EmailField
    code: str = CodeField
    password: str = PasswordField
    """The current password: proves the verifier also owns the credential (anti pre-hijack)."""


class ResetPasswordRequest(ApiModel):
    email: str = EmailField
    code: str = CodeField
    new_password: str = PasswordField


class RefreshRequest(ApiModel):
    refresh_token: str | None = Field(default=None, max_length=512)
    """Native clients. Web clients send the HttpOnly cookie instead (and `X-Cupii-Client: web`)."""


class LogoutRequest(ApiModel):
    refresh_token: str | None = Field(default=None, max_length=512)


class OidcNonce(ApiModel):
    nonce: str
    expires_at: datetime


class OidcSignInRequest(ApiModel):
    id_token: str = Field(min_length=10, max_length=8192)
    nonce: str = Field(min_length=16, max_length=128)
    accepted_documents: list[DocumentAcceptance] = Field(default_factory=list, max_length=10)


PhoneField = Field(min_length=3, max_length=32)
RegionField = Field(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")


class PhoneCodeRequest(ApiModel):
    """`phone` as typed (national or with `+prefix`); `region` = country picked (e.g. `ES`)."""

    phone: str = PhoneField
    region: str | None = RegionField


class PhoneVerifyRequest(ApiModel):
    phone: str = PhoneField
    region: str | None = RegionField
    code: str = CodeField
    accepted_documents: list[DocumentAcceptance] = Field(default_factory=list, max_length=10)
    """Only needed when the number has no account yet (422 `documents_required` otherwise)."""


class PhoneLinkRequest(ApiModel):
    phone: str = PhoneField
    region: str | None = RegionField
    code: str = CodeField


class AddEmailRequest(ApiModel):
    email: str = EmailField
    code: str = CodeField
    password: str | None = Field(default=None, max_length=1024)
    """Required when the account has no password yet (email sign-in is email + password)."""


class SetPasswordRequest(ApiModel):
    new_password: str = PasswordField


class RemovePasswordRequest(ApiModel):
    current_password: str = PasswordField


class OidcLinkRequest(ApiModel):
    id_token: str = Field(min_length=10, max_length=8192)
    nonce: str = Field(min_length=16, max_length=128)


class DeclareAgeRequest(ApiModel):
    birth_date: str = Field(min_length=8, max_length=10)
    """ISO `YYYY-MM-DD`; validated by the server (invalid/future/under 18)."""
    confirms_adult: bool


class ConsentDecision(ApiModel):
    kind: ConsentKind
    version: str = Field(min_length=1, max_length=40)
    granted: bool


class ConsentsUpdate(ApiModel):
    decisions: list[ConsentDecision] = Field(min_length=1, max_length=10)


class ChangePasswordRequest(ApiModel):
    current_password: str = PasswordField
    new_password: str = PasswordField


class DeleteAccountRequest(ApiModel):
    password: str | None = Field(default=None, max_length=1024)
    """Required when the account has a password; social-only accounts need a recent sign-in."""
    confirm: Literal["DELETE"]


class SessionInfo(ApiModel):
    id: UUID
    current: bool
    client_type: ClientType
    device_label: str | None
    created_at: datetime
    last_seen_at: datetime


class SessionList(ApiModel):
    sessions: list[SessionInfo]


class AccountDeleted(ApiModel):
    status: Literal["deleted"] = "deleted"
    # True while stored files (photos) still await physical deletion (retried by maintenance).
    storage_cleanup_pending: bool = False
    receipt_token: str
    """Shown once: looks the deletion status up for 30 days. Never put it in a URL."""


# ------------------------------------------------------------------------------ web deletion
OptionalEmailField = Field(default=None, min_length=3, max_length=320)
OptionalPhoneField = Field(default=None, min_length=3, max_length=32)


class DeletionCodeRequest(ApiModel):
    """Exactly one of `email` or `phone` (with `region` for national numbers)."""

    email: str | None = OptionalEmailField
    phone: str | None = OptionalPhoneField
    region: str | None = RegionField

    @model_validator(mode="after")
    def _one_identifier(self) -> Self:
        if (self.email is None) == (self.phone is None):
            msg = "Send exactly one of email or phone."
            raise ValueError(msg)
        return self


class DeletionConfirmRequest(DeletionCodeRequest):
    code: str = CodeField
    confirm: Literal[True]


class DeletionResult(ApiModel):
    receipt_token: str
    status: DeletionStatus


class DeletionStatusRequest(ApiModel):
    receipt_token: str = Field(min_length=20, max_length=128)


class DeletionStatusResult(ApiModel):
    status: DeletionStatus
    deleted_at: datetime
