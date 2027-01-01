"""Read models returned by the identity use cases (mapped to HTTP schemas by `presentation`)."""

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

from cupid_api.modules.identity.domain.vocabulary import (
    AccountRequirement,
    AccountStatus,
    AgeStatus,
    AuthProvider,
    ClientType,
    ConsentContext,
    ConsentKind,
    ConsentStatus,
    DeletionStatus,
)


@dataclass(frozen=True, slots=True)
class RequestInfo:
    ip: str
    client_type: ClientType = ClientType.NATIVE
    device_label: str | None = None


@dataclass(frozen=True, slots=True)
class ConsentSnapshot:
    kind: ConsentKind
    version: str
    status: ConsentStatus
    recorded_at: datetime
    required: bool
    current: bool


@dataclass(frozen=True, slots=True)
class IdentitySnapshot:
    provider: AuthProvider
    email_hint: str | None
    linked_at: datetime


@dataclass(frozen=True, slots=True)
class AccountSnapshot:
    id: UUID
    email: str | None
    email_verified: bool
    status: AccountStatus
    age_status: AgeStatus
    birth_date: date | None
    requirements: list[AccountRequirement]
    consents: list[ConsentSnapshot]
    has_password: bool
    identities: list[IdentitySnapshot]
    created_at: datetime
    # Phase 14B: the verified number, masked (`+34 ••• ••• 678`), and when it was linked.
    phone_hint: str | None = None
    phone_linked_at: datetime | None = None
    # Phase 15: an under-18 declaration locked further declarations.
    age_declaration_locked: bool = False


@dataclass(frozen=True, slots=True)
class IssuedSession:
    session_id: UUID
    access_token: str
    access_token_expires_at: datetime
    refresh_token: str
    refresh_token_expires_at: datetime
    account: AccountSnapshot


@dataclass(frozen=True, slots=True)
class SessionSnapshot:
    id: UUID
    current: bool
    client_type: ClientType
    device_label: str | None
    created_at: datetime
    last_seen_at: datetime


@dataclass(frozen=True, slots=True)
class NonceIssued:
    nonce: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class ConsentChange:
    kind: ConsentKind
    version: str
    granted: bool


@dataclass(frozen=True, slots=True)
class OidcRequest:
    id_token: str
    nonce: str
    accepted_documents: list[tuple[ConsentKind, str]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class PhoneCodeIssued:
    """Phase 14B: identical for every number (exists or not): only timings, never state."""

    resend_after_seconds: int
    expires_in_seconds: int


@dataclass(frozen=True, slots=True)
class ConsentHistoryEntry:
    kind: ConsentKind
    version: str
    status: ConsentStatus
    recorded_at: datetime
    context: ConsentContext | None


@dataclass(frozen=True, slots=True)
class DeletionOutcome:
    receipt_token: str
    storage_pending: bool

    def __repr__(self) -> str:  # the receipt token never reaches a log
        return f"DeletionOutcome(storage_pending={self.storage_pending})"


@dataclass(frozen=True, slots=True)
class DeletionState:
    status: DeletionStatus
    deleted_at: datetime
