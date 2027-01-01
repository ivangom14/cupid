"""Application settings, loaded from environment variables and an optional `.env` file."""

import base64
import binascii
import hashlib
import hmac
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from cupid_api import __version__

AppEnv = Literal["development", "test", "staging", "production"]
SmsProvider = Literal["disabled", "memory", "file", "twilio"]
# Default regions for phone sign-in: Spain first, then EU/EEA, UK, Switzerland and the Americas
# with Spanish-speaking communities. Operators narrow it (SMS_ALLOWED_REGIONS) as needed.
DEFAULT_SMS_REGIONS = (
    "ES", "PT", "FR", "IT", "DE", "AT", "BE", "NL", "LU", "IE", "DK", "SE", "FI", "PL",
    "CZ", "GR", "RO", "BG", "HR", "SI", "SK", "HU", "EE", "LV", "LT", "MT", "CY", "NO",
    "IS", "CH", "GB", "AD", "US", "CA", "MX", "AR", "CO", "CL", "PE", "UY", "EC", "VE",
    "BO", "PY", "CR", "PA", "DO", "GT", "SV", "HN", "NI",
)  # fmt: skip
EmailBackend = Literal["smtp", "memory", "console"]

# apps/api/.env, independent of the current working directory.
_API_DIR = Path(__file__).resolve().parents[3]
_ENV_FILE = _API_DIR / ".env"

DEFAULT_DATABASE_URL = "postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid"
DEFAULT_TEST_DATABASE_URL = (
    "postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid_test"
)
_DEV_ENVS: frozenset[str] = frozenset({"development", "test"})
_DEPLOYED_ENVS: frozenset[str] = frozenset({"staging", "production"})
_LOOPBACK_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})
# Public development-only secret (never valid in staging/production).
DEV_AUTH_TOKEN_SECRET = "dev-only-insecure-auth-token-secret-change-me-0123456789"  # noqa: S105
# Phase 14 (ADR 0032): shared password of the controlled test accounts in development/test only.
# Never accepted in staging (an explicit TEST_ACCOUNT_PASSWORD is required) nor in production.
SHARED_TEST_ACCOUNT_PASSWORD = "123456ivan"  # noqa: S105
_WEAK_PASSWORDS = {"", "cupid_dev_password", "cupid", "postgres", "password", "changeme"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "cupii"
    # Phase 13 (B-03): REQUIRED, no default. A missing or unknown APP_ENV refuses to start (a
    # deployment must never fall back to development: public secret, admin panel, no MFA).
    app_env: AppEnv
    api_version: str = __version__
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Secrets are SecretStr so they never leak through repr()/logs.
    database_url: SecretStr = SecretStr(DEFAULT_DATABASE_URL)
    test_database_url: SecretStr = SecretStr(DEFAULT_TEST_DATABASE_URL)

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:8081", "http://localhost:19006"]
    )

    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)
    db_pool_timeout: float = Field(default=30.0, gt=0)
    db_pool_recycle: int = Field(default=1800, ge=-1)
    db_connect_timeout: int = Field(default=5, ge=1)
    db_ready_timeout: float = Field(default=2.0, gt=0)
    # Phase 13 (A-02): server-side guards set on every pooled connection (milliseconds, 0 = off).
    # A runaway statement, a lock wait or a forgotten open transaction cannot pin the small pool.
    # Code that legitimately needs longer (e.g. maintenance CLIs) raises them with `SET LOCAL`.
    db_statement_timeout_ms: int = Field(default=30_000, ge=0)
    db_lock_timeout_ms: int = Field(default=10_000, ge=0)
    db_idle_in_transaction_timeout_ms: int = Field(default=60_000, ge=0)
    # Phase 13 (A-01): background retention loop (purges already defined per module). 0 = off.
    retention_interval_seconds: int = Field(default=3600, ge=0)

    # The Phase 2 development sandbox (`/api/v1/me/*` + `X-Dev-User-Id`) was retired in Phase 4
    # (ADR 0015): `/me/*` is authenticated and persisted. DEV_SANDBOX_ENABLED is ignored.

    # Profile photos (Phase 4, ADR 0014). Files live outside PostgreSQL behind the `ObjectStorage`
    # port; the local backend writes under `media_root` (persistent volume, never served directly).
    media_backend: Literal["local"] = "local"
    media_root: Path = Field(default=_API_DIR / "var" / "media")
    # Key for signed, short-lived photo URLs. Unset = derived from AUTH_TOKEN_SECRET (HMAC).
    media_url_secret: SecretStr | None = None
    media_url_ttl_seconds: int = Field(default=21600, ge=300, le=86400)
    photo_processing_concurrency: int = Field(default=2, ge=1, le=8)
    photo_uploads_per_hour: int = Field(default=30, ge=1)
    photo_pending_ttl_seconds: int = Field(default=3600, ge=60)
    photo_delete_grace_seconds: int = Field(default=300, ge=0)
    # Background maintenance (expired uploads, deferred deletions, orphans). 0 = disabled.
    photo_maintenance_interval_seconds: int = Field(default=300, ge=0)
    # Reputation processing loop (Phase 10): capture, queue and ranking. 0 = disabled.
    reputation_interval_seconds: int = Field(default=60, ge=0)
    # JSON bodies are small; larger ones get 413 before parsing (photo content has its own limit).
    request_body_max_bytes: int = Field(default=262_144, ge=1024)

    # ---- identity (Phase 3; ADR 0013) ----
    # HMAC key for access JWTs (HS256) and for hashing email codes / rate-limit keys.
    auth_token_secret: SecretStr = SecretStr(DEV_AUTH_TOKEN_SECRET)
    auth_issuer: str = "cupii"
    auth_audience: str = "cupii-app"
    access_token_ttl_seconds: int = Field(default=600, ge=60, le=3600)
    refresh_idle_days: int = Field(default=30, ge=1)
    refresh_absolute_days: int = Field(default=90, ge=1)
    refresh_grace_seconds: int = Field(default=15, ge=0, le=120)
    verification_code_ttl_minutes: int = Field(default=30, ge=1)
    reset_code_ttl_minutes: int = Field(default=15, ge=1)
    code_max_attempts: int = Field(default=5, ge=1)
    # Refresh cookie `Secure` flag. `false` only with an explicit APP_ENV=development|test.
    auth_cookie_secure: bool = True

    email_backend: EmailBackend = "smtp"
    smtp_host: str = "localhost"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = False
    # Phase 14: implicit TLS (SMTPS, usually port 465). Mutually exclusive with STARTTLS.
    smtp_ssl: bool = False
    smtp_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    # Attempts per message on transient failures (connection, 4xx). Permanent 5xx: no retry.
    email_max_attempts: int = Field(default=3, ge=1, le=5)
    email_retry_base_seconds: float = Field(default=2.0, ge=0, le=60)
    email_from: str = "cupii <no-reply@cupii.local>"
    # Optional Reply-To (e.g. a support mailbox). The From domain must be verified (SPF/DKIM).
    email_reply_to: str | None = None

    # ---- controlled test accounts (Phase 14; ADR 0032) ----
    # `*full@example.com` accounts created by the test-accounts CLI. Unset = on in development and
    # test only. Staging may opt in explicitly (closed beta); production NEVER (start-up refuses).
    test_accounts_enabled: bool | None = None
    # Password of accounts created by the CLI/seed. Unset: the shared development password in
    # development/test; staging requires an explicit one, different from the shared one.
    test_account_password: SecretStr | None = None

    # ---- phone sign-in (Phase 14B; ADR 0033) ----
    # `disabled` (default): no phone method. `memory`: tests only (nothing leaves the process).
    # `file`: development only, one text file per SMS under SMS_FILE_DIR (a local outbox, never
    # the logs). `twilio`: real SMS (paid: needs explicit authorisation and the TWILIO_* values).
    sms_provider: SmsProvider = "disabled"
    sms_file_dir: Path = Path("var/sms-outbox")
    sms_code_ttl_minutes: int = Field(default=10, ge=1, le=30)
    # Minimum seconds between two codes for the same number (resend cooldown).
    sms_resend_seconds: int = Field(default=60, ge=10, le=600)
    # Codes per number per rolling 24 h (persisted: survives restarts) and for the whole service
    # (cost guard against SMS pumping: when reached, nobody gets a code until the window rolls).
    sms_per_number_daily: int = Field(default=10, ge=1, le=50)
    sms_daily_cap: int = Field(default=500, ge=1)
    # ISO 3166-1 alpha-2 regions whose MOBILE numbers are accepted (toll-fraud containment).
    sms_allowed_regions: list[str] = Field(default_factory=lambda: list(DEFAULT_SMS_REGIONS))
    sms_sender_name: str = "cupii"
    twilio_account_sid: str | None = None
    twilio_auth_token: SecretStr | None = None
    # One of the two: a sender number in E.164 or a Messaging Service SID (recommended).
    twilio_from_number: str | None = None
    twilio_messaging_service_sid: str | None = None
    twilio_timeout_seconds: float = Field(default=10.0, gt=0, le=30)

    # Empty list = provider disabled.
    apple_client_ids: list[str] = Field(default_factory=list)
    google_client_ids: list[str] = Field(default_factory=list)

    # Argon2id (RFC 9106 low-memory profile by default); tests use minimal parameters.
    password_hash_time_cost: int = Field(default=3, ge=1)
    password_hash_memory_cost_kib: int = Field(default=65536, ge=8)
    password_hash_parallelism: int = Field(default=4, ge=1)
    breached_password_check_enabled: bool = False

    # ---- matchmaking (Phase 5; ADR 0016) ----
    # Seconds between background generation/expiry runs in the API process. 0 = disabled (tests).
    matchmaking_generation_interval_seconds: int = Field(default=60, ge=0)
    # Optional JSON with engine parameters (unknown keys are an error).
    matchmaking_config_path: Path | None = None

    # ---- community evaluations (Phase 6; ADR 0017/0018) ----
    # Optional JSON `{preset?, support?, cycle?, abuse?}` overriding the preset (unknown keys fail).
    evaluations_policy_file: Path | None = None
    # Named preset of thresholds (`default`, `small-community`): see evaluations/domain/policy.py.
    evaluations_policy_preset: str = "default"
    # Phase 7 (ADR 0019 §5): recommendation policy preset ("default" | "small-community").
    connections_policy_preset: str = "default"

    # ---- trust & safety (Phase 8; ADR 0022/0023) ----
    # `post_review`: technically valid photos are visible to authorised third parties while they
    # wait for review; `pre_review`: only `approved` ones are. Mandatory in staging/production.
    photo_publication_policy: Literal["post_review", "pre_review"] | None = None
    # Static admin panel served by the API at /admin/. None = on in development/test only.
    admin_panel_enabled: bool | None = None
    admin_panel_dir: Path = Field(default=_API_DIR.parent / "admin")
    # Sign-in must be this recent for high-impact measures (403 `reauthentication_required`).
    admin_reauth_window_minutes: int = Field(default=15, ge=1, le=240)
    # Environments where every admin request needs a session elevated by TOTP (ADR 0034).
    admin_mfa_enforced_envs: list[str] = Field(default_factory=lambda: ["staging", "production"])
    admin_requests_per_minute: int = Field(default=240, ge=1)
    # Phase 15 (ADR 0034): admin TOTP. AES-256-GCM keys that encrypt the TOTP secrets at rest
    # (JSON `{"<version>": "<base64url 32 bytes>"}`), independent of every other secret; required
    # in staging/production. Development/test without keys derive one from AUTH_TOKEN_SECRET.
    admin_mfa_encryption_keys: dict[str, SecretStr] = Field(default_factory=dict)
    admin_mfa_active_key_version: str | None = None
    # How long a session stays elevated after a second factor (high-impact measures also need the
    # recent sign-in of `admin_reauth_window_minutes`).
    admin_mfa_session_hours: int = Field(default=12, ge=1, le=24)

    # ---- public contact channels and pages (Phase 15, ADR 0036) ----
    # NEVER invented: empty until the owner provides them. The app and the public pages show
    # «canal pendiente de configurar» while empty; production refuses to start without the
    # safety and privacy contacts (store and legal requirement).
    contact_safety_email: str | None = None
    contact_privacy_email: str | None = None
    contact_child_safety_email: str | None = None
    contact_support_url: str | None = None
    # Public static pages (/legal/*, /cuenta/eliminar) served from apps/public-web.
    public_pages_enabled: bool = True
    public_pages_dir: Path = Field(default=_API_DIR.parent / "public-web")
    # Days a deletion receipt can be looked up (it holds no personal data).
    deletion_receipt_days: int = Field(default=30, ge=1, le=90)

    # ---- automated content scanning (Phase 15, ADR 0035) ----
    # `disabled` (default): nothing is scanned or sent anywhere. `fake`: deterministic local
    # scanner for tests only. No real provider exists (needs authorisation, DPA and DPIA).
    content_scan_provider: Literal["disabled", "fake"] = "disabled"

    # ---- suspension-evasion guard (Phase 13, B-01; ADR 0028) ----
    # HMAC-SHA-256 keys for the irreversible email identifier kept while a suspension justifies it
    # (JSON `{"<version>": "<secret>"}`). Independent of AUTH_TOKEN_SECRET / MEDIA_URL_SECRET.
    # Rotation: add a new version and make it active; keep old versions configured while guards
    # written with them are still in force (start-up refuses otherwise, never silently).
    evasion_hmac_keys: dict[str, SecretStr] = Field(default_factory=dict)
    evasion_hmac_active_version: str | None = None
    # PROVISIONAL retention after the suspension ends, PENDING LEGAL REVIEW before the beta.
    evasion_retention_days: int = Field(default=180, ge=1, le=730)

    # ---- notifications (Phase 12; ADR 0027) ----
    # Background loop: capture of events, processing, push dispatch, receipts. 0 = disabled.
    notifications_interval_seconds: int = Field(default=5, ge=0)
    # `disabled`: the in-app center works, no push deliveries are created (default: no external
    # service without explicit configuration). `expo`: Expo Push Service (needs a development
    # build with an EAS projectId on the phone). `fake`: in-memory provider, tests only.
    push_provider: Literal["disabled", "expo", "fake"] = "disabled"
    # Expo «enhanced push security» access token (required by `expo` in staging/production).
    expo_access_token: SecretStr | None = None
    expo_push_timeout_seconds: float = Field(default=10.0, gt=0, le=60)

    # ---- LLM (S1: Cupid quips). DISABLED by default: nothing is sent anywhere unless it is
    # explicitly enabled and configured. `fake` is a scripted generator for tests only.
    llm_enabled: bool = False
    llm_provider: Literal["disabled", "anthropic", "fake"] = "disabled"
    llm_model: str | None = None
    llm_api_key: SecretStr | None = None
    llm_timeout_seconds: float = Field(default=8.0, ge=1, le=20)
    llm_max_output_tokens: int = Field(default=1024, ge=64, le=4096)
    # Optional: current Claude models reject it.
    llm_temperature: float | None = Field(default=None, ge=0, le=1)
    llm_effort: Literal["low", "medium", "high"] = "low"
    # Provider calls per UTC day, across all pairs (cost ceiling). 0 = no calls.
    llm_daily_generation_cap: int = Field(default=2000, ge=0)
    quip_endpoint_rate_per_minute: int = Field(default=30, ge=1)
    # Keep the last rejected provider output of each pair (and the rule) in the DB for analysis.
    # Unset = only in development/test. Never logged; deleted with the pair.
    quip_store_rejected: bool | None = None

    rate_limit_enabled: bool = True
    # Number of trusted reverse proxies in front of the API (0 = ignore X-Forwarded-For).
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)
    # Phase 9: global ceiling of simultaneous chat WebSockets of this (single) API instance.
    chat_ws_max_connections: int = Field(default=2000, ge=1)

    @field_validator("llm_model", "llm_api_key", "llm_temperature", mode="before")
    @classmethod
    def _empty_is_unset(cls, value: object) -> object:
        """`.env.example` ships these keys empty: an empty value means «not configured»."""
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        return None if isinstance(raw, str) and not raw.strip() else value

    @property
    def test_accounts_allowed(self) -> bool:
        """Whether controlled test accounts may exist, sign in and be created here."""
        if self.app_env == "production":
            return False
        if self.test_accounts_enabled is not None:
            return self.test_accounts_enabled
        return self.app_env in _DEV_ENVS

    def test_accounts_password(self) -> str:
        """Password for accounts created by the CLI/seed (only callable where allowed)."""
        if not self.test_accounts_allowed:
            msg = "controlled test accounts are disabled in this environment"
            raise RuntimeError(msg)
        if self.test_account_password is not None:
            return self.test_account_password.get_secret_value()
        return SHARED_TEST_ACCOUNT_PASSWORD

    @property
    def docs_enabled(self) -> bool:
        return self.app_env != "production"

    @property
    def store_rejected_quips(self) -> bool:
        if self.quip_store_rejected is not None:
            return self.quip_store_rejected
        return self.app_env in _DEV_ENVS

    @model_validator(mode="after")
    def _identity_guard(self) -> Self:
        """Identity secrets and transports that must never be weak/dev-only when deployed."""
        explicit_dev = self.app_env in _DEV_ENVS and "app_env" in self.model_fields_set
        secret = self.auth_token_secret.get_secret_value()
        if self.app_env != "test" and (
            "auth_token_secret" not in self.model_fields_set or secret == DEV_AUTH_TOKEN_SECRET
        ):
            # B-03: the public development secret is a test-only fallback (`make env` writes a
            # random one for development).
            msg = "AUTH_TOKEN_SECRET must be set explicitly (the built-in secret is test-only)"
            raise ValueError(msg)
        if self.app_env != "test" and len(secret.encode()) < 32:
            msg = "AUTH_TOKEN_SECRET must be at least 32 bytes"
            raise ValueError(msg)
        if not self.auth_cookie_secure and not explicit_dev:
            msg = "auth_cookie_secure=false requires APP_ENV set explicitly to development or test"
            raise ValueError(msg)
        if self.email_backend == "console" and self.app_env != "development":
            msg = "email_backend=console is only allowed in development"
            raise ValueError(msg)
        if self.email_backend == "memory" and self.app_env in _DEPLOYED_ENVS:
            msg = "email_backend=memory is not allowed in staging/production"
            raise ValueError(msg)
        if "null" in (o.strip().lower() for o in self.cors_origins):
            msg = "cors_origins must not contain 'null'"
            raise ValueError(msg)
        if self.app_env in _DEPLOYED_ENVS:
            if "*" in self.cors_origins:
                msg = "staging/production must not allow wildcard CORS origins"
                raise ValueError(msg)
            # One-time codes (verification and password reset) travel in these messages: a remote
            # relay must be reached over TLS (also without credentials). Only a loopback relay
            # (local sidecar) may be plain.
            if (
                self.email_backend == "smtp"
                and not (self.smtp_starttls or self.smtp_ssl)
                and (
                    self.smtp_username
                    or self.smtp_password
                    or self.smtp_host.strip().lower() not in _LOOPBACK_HOSTS
                )
            ):
                msg = (
                    "staging/production require SMTP_STARTTLS=true or SMTP_SSL=true for a"
                    " non-loopback SMTP relay"
                )
                raise ValueError(msg)
            if self.password_hash_memory_cost_kib < 19456 or self.password_hash_time_cost < 2:
                msg = "staging/production require Argon2id m>=19456 KiB and t>=2"
                raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _phase14_guard(self) -> Self:
        """Test accounts and real email: nothing dev-only is enabled by default when deployed."""
        if self.smtp_starttls and self.smtp_ssl:
            msg = "SMTP_STARTTLS and SMTP_SSL are mutually exclusive"
            raise ValueError(msg)
        if self.app_env == "production" and self.test_accounts_enabled:
            msg = "controlled test accounts are never enabled in production"
            raise ValueError(msg)
        if self.app_env == "staging" and self.test_accounts_enabled:
            pwd = self.test_account_password
            if pwd is None or pwd.get_secret_value() == SHARED_TEST_ACCOUNT_PASSWORD:
                msg = "staging test accounts require their own TEST_ACCOUNT_PASSWORD"
                raise ValueError(msg)
        if self.app_env in _DEPLOYED_ENVS:
            if self.email_backend != "smtp":
                msg = "staging/production require EMAIL_BACKEND=smtp"
                raise ValueError(msg)
            sender = self.email_from.strip().lower()
            if sender.rstrip(">").endswith((".local", "@localhost", "example.com")):
                msg = "staging/production require EMAIL_FROM on a verified sending domain"
                raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _phone_guard(self) -> Self:
        """Phase 14B: no dev/test SMS backend outside its environment; a real one is complete."""
        if self.sms_provider == "memory" and self.app_env != "test":
            msg = "SMS_PROVIDER=memory is only allowed in test"
            raise ValueError(msg)
        if self.sms_provider == "file" and self.app_env != "development":
            msg = "SMS_PROVIDER=file is only allowed in development"
            raise ValueError(msg)
        if self.sms_provider == "twilio":
            token = self.twilio_auth_token.get_secret_value() if self.twilio_auth_token else ""
            if not self.twilio_account_sid or not token:
                msg = "SMS_PROVIDER=twilio requires TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN"
                raise ValueError(msg)
            if bool(self.twilio_from_number) == bool(self.twilio_messaging_service_sid):
                msg = "set exactly one of TWILIO_FROM_NUMBER / TWILIO_MESSAGING_SERVICE_SID"
                raise ValueError(msg)
        regions = [r.strip().upper() for r in self.sms_allowed_regions if r.strip()]
        if not regions or any(len(r) != 2 or not r.isalpha() for r in regions):
            msg = "SMS_ALLOWED_REGIONS must list ISO 3166-1 alpha-2 codes"
            raise ValueError(msg)
        self.sms_allowed_regions = regions
        return self

    @property
    def phone_auth_enabled(self) -> bool:
        return self.sms_provider != "disabled"

    @model_validator(mode="after")
    def _moderation_guard(self) -> Self:
        if self.admin_panel_enabled is None:
            self.admin_panel_enabled = self.app_env in _DEV_ENVS
        if self.photo_publication_policy is None:
            self.photo_publication_policy = (
                "pre_review" if self.app_env in _DEPLOYED_ENVS else "post_review"
            )
        if self.app_env in _DEPLOYED_ENVS and self.photo_publication_policy != "pre_review":
            msg = "staging/production require PHOTO_PUBLICATION_POLICY=pre_review"
            raise ValueError(msg)
        if self.app_env in _DEPLOYED_ENVS:
            # B-04: deployed environments cannot opt out of the admin MFA gate or rate limits.
            if self.app_env not in self.admin_mfa_enforced_envs:
                msg = "ADMIN_MFA_ENFORCED_ENVS must include the deployed APP_ENV"
                raise ValueError(msg)
            if not self.rate_limit_enabled:
                msg = "staging/production require RATE_LIMIT_ENABLED=true"
                raise ValueError(msg)
        if self.app_env == "production" and self.admin_panel_enabled:
            msg = "the admin panel is never served in production"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _evasion_guard(self) -> Self:
        keys = self.evasion_hmac_keys
        if self.app_env in _DEPLOYED_ENVS:
            if not keys or self.evasion_hmac_active_version is None:
                msg = "staging/production require EVASION_HMAC_KEYS and EVASION_HMAC_ACTIVE_VERSION"
                raise ValueError(msg)
            others = {self.auth_token_secret.get_secret_value()}
            if self.media_url_secret is not None:
                others.add(self.media_url_secret.get_secret_value())
            for value in keys.values():
                raw = value.get_secret_value()
                if len(raw.encode()) < 32:
                    msg = "each EVASION_HMAC_KEYS secret must be at least 32 bytes"
                    raise ValueError(msg)
                if raw in others:
                    msg = "EVASION_HMAC_KEYS must be independent of the other secrets"
                    raise ValueError(msg)
        if keys and (self.evasion_hmac_active_version not in keys):
            msg = "EVASION_HMAC_ACTIVE_VERSION must name one of EVASION_HMAC_KEYS"
            raise ValueError(msg)
        if not keys and self.evasion_hmac_active_version is not None:
            msg = "EVASION_HMAC_ACTIVE_VERSION set without EVASION_HMAC_KEYS"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _admin_mfa_guard(self) -> Self:
        keys = self.admin_mfa_encryption_keys
        missing = not keys or self.admin_mfa_active_key_version is None
        if self.app_env in _DEPLOYED_ENVS and missing:
            msg = (
                "staging/production require ADMIN_MFA_ENCRYPTION_KEYS and"
                " ADMIN_MFA_ACTIVE_KEY_VERSION"
            )
            raise ValueError(msg)
        if keys:
            if self.admin_mfa_active_key_version not in keys:
                msg = "ADMIN_MFA_ACTIVE_KEY_VERSION must name one of ADMIN_MFA_ENCRYPTION_KEYS"
                raise ValueError(msg)
            others = {self.auth_token_secret.get_secret_value()}
            others |= {k.get_secret_value() for k in self.evasion_hmac_keys.values()}
            if self.media_url_secret is not None:
                others.add(self.media_url_secret.get_secret_value())
            for value in keys.values():
                raw = value.get_secret_value()
                try:
                    decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
                except (ValueError, binascii.Error):
                    decoded = b""
                if len(decoded) != 32:
                    msg = "each ADMIN_MFA_ENCRYPTION_KEYS value must be 32 bytes in base64url"
                    raise ValueError(msg)
                if raw in others:
                    msg = "ADMIN_MFA_ENCRYPTION_KEYS must be independent of the other secrets"
                    raise ValueError(msg)
        elif self.admin_mfa_active_key_version is not None:
            msg = "ADMIN_MFA_ACTIVE_KEY_VERSION set without ADMIN_MFA_ENCRYPTION_KEYS"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _public_contact_guard(self) -> Self:
        if self.content_scan_provider == "fake" and self.app_env != "test":
            msg = "content_scan_provider=fake is only allowed in tests"
            raise ValueError(msg)
        if self.app_env == "production" and (
            not self.contact_safety_email or not self.contact_privacy_email
        ):
            msg = "production requires CONTACT_SAFETY_EMAIL and CONTACT_PRIVACY_EMAIL"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _push_guard(self) -> Self:
        if self.push_provider == "fake" and self.app_env != "test":
            msg = "push_provider=fake is only allowed in tests"
            raise ValueError(msg)
        if (
            self.push_provider == "expo"
            and self.app_env in _DEPLOYED_ENVS
            and self.expo_access_token is None
        ):
            msg = "push_provider=expo requires EXPO_ACCESS_TOKEN in staging/production"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _llm_guard(self) -> Self:
        if self.llm_provider == "fake" and self.app_env != "test":
            msg = "llm_provider=fake is only allowed in tests"
            raise ValueError(msg)
        if not self.llm_enabled:
            return self
        if self.llm_provider == "disabled":
            msg = "LLM_ENABLED=true requires LLM_PROVIDER"
            raise ValueError(msg)
        if self.llm_provider == "anthropic" and (self.llm_api_key is None or not self.llm_model):
            msg = "LLM_PROVIDER=anthropic requires LLM_API_KEY and LLM_MODEL"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _production_guard(self) -> Self:
        if self.app_env == "production":
            password = make_url(self.database_url.get_secret_value()).password
            if password is None or password in _WEAK_PASSWORDS:
                msg = "production requires non-default database credentials"
                raise ValueError(msg)
            if "*" in self.cors_origins:
                msg = "production must not allow wildcard CORS origins"
                raise ValueError(msg)
        if self.app_env in _DEPLOYED_ENVS:
            if not self.media_root.is_absolute():
                msg = "staging/production require an absolute MEDIA_ROOT"
                raise ValueError(msg)
            if (
                self.media_url_secret is not None
                and len(self.media_url_secret.get_secret_value().encode()) < 32
            ):
                msg = "MEDIA_URL_SECRET must be at least 32 bytes"
                raise ValueError(msg)
        return self

    def evasion_keys(self) -> tuple[str, dict[str, bytes]]:
        """(active version, {version: key}) for the suspension-evasion guard (B-01).

        Development/test without explicit keys use one key derived from AUTH_TOKEN_SECRET under
        its own label (`dev`); staging/production always have explicit keys (validator above).
        """
        if self.evasion_hmac_keys:
            assert self.evasion_hmac_active_version is not None  # noqa: S101 (validated)
            return self.evasion_hmac_active_version, {
                v: k.get_secret_value().encode() for v, k in self.evasion_hmac_keys.items()
            }
        base = self.auth_token_secret.get_secret_value().encode()
        return "dev", {"dev": hmac.new(base, b"cupii-evasion-guard-v1", hashlib.sha256).digest()}

    def admin_mfa_keys(self) -> tuple[str, dict[str, bytes]]:
        """(active version, {version: 32-byte AES key}) for admin TOTP secrets (ADR 0034).

        Development/test without explicit keys derive one key from AUTH_TOKEN_SECRET (`dev`).
        """
        if self.admin_mfa_encryption_keys:
            assert self.admin_mfa_active_key_version is not None  # noqa: S101 (validated)
            out: dict[str, bytes] = {}
            for version, key in self.admin_mfa_encryption_keys.items():
                raw = key.get_secret_value()
                out[version] = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
            return self.admin_mfa_active_key_version, out
        base = self.auth_token_secret.get_secret_value().encode()
        return "dev", {"dev": hmac.new(base, b"cupii-admin-mfa-v1", hashlib.sha256).digest()}

    def media_signing_key(self) -> bytes:
        """Key for signed photo URLs: MEDIA_URL_SECRET, or derived from AUTH_TOKEN_SECRET."""
        if self.media_url_secret is not None:
            return self.media_url_secret.get_secret_value().encode()
        base = self.auth_token_secret.get_secret_value().encode()
        return hmac.new(base, b"cupii-media-url-v1", hashlib.sha256).digest()

    def connection_media_signing_key(self) -> bytes:
        """Key for recommendation/match media URLs (Phase 7): derived, and DIFFERENT from the keys
        of `/media/photos` and `/media/assignments` (no signature opens another surface)."""
        return hmac.new(
            self.media_signing_key(), b"cupii-connection-media-v1", hashlib.sha256
        ).digest()

    def assignment_media_signing_key(self) -> bytes:
        """Key for assignment-bound media URLs: derived from the media key, but a DIFFERENT key
        (a `/media/photos` signature is never valid for `/media/assignments`, and vice versa)."""
        return hmac.new(
            self.media_signing_key(), b"cupii-assignment-media-v1", hashlib.sha256
        ).digest()


@lru_cache
def get_settings() -> Settings:
    return Settings()
