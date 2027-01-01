"""Closed vocabularies shared by the identity layers (re-exported by `presentation.schemas`)."""

from enum import StrEnum


class AccountStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    DELETED = "deleted"


class AgeStatus(StrEnum):
    UNDECLARED = "undeclared"
    DECLARED = "declared"
    VERIFIED = "verified"


class AccountRequirement(StrEnum):
    VERIFY_EMAIL = "verify_email"
    ACCEPT_DOCUMENTS = "accept_documents"
    DECLARE_AGE = "declare_age"


class AuthProvider(StrEnum):
    APPLE = "apple"
    GOOGLE = "google"


class ClientType(StrEnum):
    NATIVE = "native"
    WEB = "web"


class ConsentKind(StrEnum):
    TERMS_OF_USE = "terms_of_use"
    PRIVACY_NOTICE = "privacy_notice"
    ADULT_DECLARATION = "adult_declaration"
    SENSITIVE_PROFILE_DATA = "sensitive_profile_data"
    MARKETING_EMAILS = "marketing_emails"


class ConsentStatus(StrEnum):
    ACCEPTED = "accepted"
    WITHDRAWN = "withdrawn"


class ConsentContext(StrEnum):
    """Where a consent change happened (Phase 15, `consent_records.context`)."""

    SIGN_UP = "sign_up"
    ACCOUNT_SETTINGS = "account_settings"
    PASSWORD_RESET = "password_reset"
    SUPPORT = "support"
    SYSTEM = "system"


class DeletionChannel(StrEnum):
    APP = "app"
    WEB = "web"


class DeletionStatus(StrEnum):
    COMPLETED = "completed"
    STORAGE_PENDING = "storage_pending"


class AuthErrorCode(StrEnum):
    INVALID_REQUEST = "invalid_request"
    EMAIL_INVALID = "email_invalid"
    # Phase 14: controlled test addresses (`*full@example.com`) cannot sign up publicly.
    EMAIL_RESERVED = "email_reserved"
    PASSWORD_TOO_SHORT = "password_too_short"
    PASSWORD_TOO_LONG = "password_too_long"
    PASSWORD_TOO_COMMON = "password_too_common"
    PASSWORD_CONTAINS_EMAIL = "password_contains_email"
    DOCUMENTS_REQUIRED = "documents_required"
    DOCUMENT_VERSION_OUTDATED = "document_version_outdated"
    INVALID_CREDENTIALS = "invalid_credentials"
    INVALID_OR_EXPIRED_CODE = "invalid_or_expired_code"
    ACCOUNT_DISABLED = "account_disabled"
    EMAIL_NOT_VERIFIED = "email_not_verified"
    ACCOUNT_REQUIREMENTS_PENDING = "account_requirements_pending"
    NOT_AUTHENTICATED = "not_authenticated"
    TOKEN_EXPIRED = "token_expired"
    SESSION_EXPIRED = "session_expired"
    SESSION_REVOKED = "session_revoked"
    INVALID_REFRESH_TOKEN = "invalid_refresh_token"
    REFRESH_CONFLICT = "refresh_conflict"
    CSRF_CHECK_FAILED = "csrf_check_failed"
    RATE_LIMITED = "rate_limited"
    PROVIDER_DISABLED = "provider_disabled"
    INVALID_PROVIDER_TOKEN = "invalid_provider_token"
    LINK_REQUIRED = "link_required"
    IDENTITY_IN_USE = "identity_in_use"
    LAST_SIGN_IN_METHOD = "last_sign_in_method"
    NO_PASSWORD_CREDENTIAL = "no_password_credential"
    REAUTHENTICATION_REQUIRED = "reauthentication_required"
    BIRTH_DATE_INVALID = "birth_date_invalid"
    BIRTH_DATE_IN_FUTURE = "birth_date_in_future"
    UNDERAGE = "underage"
    ADULT_CONFIRMATION_REQUIRED = "adult_confirmation_required"
    BIRTH_DATE_LOCKED = "birth_date_locked"
    # Phase 15: an under-18 declaration locks further declarations (only support can unlock).
    AGE_DECLARATION_LOCKED = "age_declaration_locked"
    # Phase 15: public web deletion (same answer for wrong, expired and unknown).
    INVALID_CODE = "invalid_code"
    CONSENT_REQUIRED_FOR_SERVICE = "consent_required_for_service"
    NOT_FOUND = "not_found"
    # Phase 14B (ADR 0033): phone numbers and linking of sign-in methods.
    PHONE_INVALID = "phone_invalid"
    PHONE_NOT_SUPPORTED = "phone_not_supported"
    PHONE_IN_USE = "phone_in_use"
    EMAIL_IN_USE = "email_in_use"
    EMAIL_ALREADY_SET = "email_already_set"
    PASSWORD_REQUIRED = "password_required"
