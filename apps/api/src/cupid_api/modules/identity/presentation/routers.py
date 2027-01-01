"""Identity HTTP routes (contract: docs/phases/contracts/03-contract.md).

Thin layer: parse the request, call `IdentityService`, map to schemas, handle the refresh cookie
(web) and send queued emails *after* the transaction committed (background task).
"""

import contextlib
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response, status

from cupid_api.modules.identity.application.container import IdentityContainer
from cupid_api.modules.identity.application.dependencies import (
    current_account,
    get_container,
    get_identity_service,
)
from cupid_api.modules.identity.application.methods import SignInMethods
from cupid_api.modules.identity.application.ports import OutboundSms, SmsDeliveryError, SmsSender
from cupid_api.modules.identity.application.service import AuthenticatedAccount, IdentityService
from cupid_api.modules.identity.application.views import (
    ConsentChange,
    IssuedSession,
    OidcRequest,
    PhoneCodeIssued,
    RequestInfo,
)
from cupid_api.modules.identity.application.web_deletion import WebDeletion
from cupid_api.modules.identity.domain.vocabulary import AuthProvider, ClientType
from cupid_api.modules.identity.presentation import cookies
from cupid_api.modules.identity.presentation import schemas as s
from cupid_api.modules.identity.presentation.mapping import (
    to_account,
    to_auth_result,
    to_consent_history,
    to_legal_documents,
    to_session_list,
)

_P = {"model": s.AuthProblem}
_COMMON: dict[int | str, dict[str, Any]] = {422: _P, 429: _P}
_AUTHED: dict[int | str, dict[str, Any]] = {401: _P, 403: _P, 422: _P, 429: _P}

auth_router = APIRouter(prefix="/auth", tags=["auth"], responses=_COMMON)
account_router = APIRouter(prefix="/account", tags=["account"], responses=_AUTHED)
legal_router = APIRouter(prefix="/legal", tags=["legal"])
deletion_router = APIRouter(
    prefix="/account-deletion", tags=["account-deletion"], responses=_COMMON
)

Service = Annotated[IdentityService, Depends(get_identity_service)]
Container = Annotated[IdentityContainer, Depends(get_container)]
Caller = Annotated[AuthenticatedAccount, Depends(current_account)]


def _info(request: Request, container: IdentityContainer) -> RequestInfo:
    client_type = cookies.client_type_of(request)
    return RequestInfo(
        ip=cookies.client_ip(request, container.settings.trusted_proxy_hops),
        client_type=client_type,
        device_label=cookies.device_label(request.headers.get("user-agent"), client_type),
    )


def _flush_emails(
    background: BackgroundTasks, service: IdentityService, container: IdentityContainer
) -> None:
    """Queued emails go out only now, after the commit (and after the response is sent)."""
    for message in service.drain_outbox():
        background.add_task(container.email.send, message)


async def _send_sms(sender: SmsSender, message: OutboundSms) -> None:
    # Failures are already logged by the adapter (kind + outcome only); the user can resend.
    with contextlib.suppress(SmsDeliveryError):
        await sender.send(message)


def _flush_sms(
    background: BackgroundTasks, service: IdentityService, container: IdentityContainer
) -> None:
    """Phase 14B: SMS go out after the commit, like emails (same answer for every number)."""
    for message in service.drain_sms():
        if container.sms is not None:
            background.add_task(_send_sms, container.sms, message)


def _code_sent(issued: PhoneCodeIssued) -> s.PhoneCodeSent:
    return s.PhoneCodeSent(
        resend_after_seconds=issued.resend_after_seconds,
        expires_in_seconds=issued.expires_in_seconds,
    )


def _auth_result(
    issued: IssuedSession, info: RequestInfo, response: Response, container: IdentityContainer
) -> s.AuthResult:
    web = info.client_type == ClientType.WEB
    if web:
        cookies.set_refresh_cookie(
            response,
            container.settings,
            issued.refresh_token,
            issued.refresh_token_expires_at,
            container.clock.now(),
        )
    return to_auth_result(issued, include_refresh_token=not web)


def _refresh_source(
    request: Request, body_token: str | None, container: IdentityContainer
) -> str | None:
    """Body token (native) or cookie (web). Cookie use requires the CSRF checks."""
    if body_token:
        return body_token
    cookie = request.cookies.get(cookies.COOKIE_NAME)
    if cookie:
        cookies.check_csrf(request, container.settings)
    return cookie or None


# ------------------------------------------------------------------------------ public
@legal_router.get("/documents", summary="Current legal documents and consents (provisional)")
async def get_legal_documents(container: Container) -> s.LegalDocuments:
    return to_legal_documents(public_pages=container.settings.public_pages_enabled)


@legal_router.get("/contacts", summary="Public contact channels (null while not configured)")
async def get_contacts(container: Container) -> s.PublicContacts:
    cfg = container.settings
    return s.PublicContacts(
        safety_email=cfg.contact_safety_email or None,
        privacy_email=cfg.contact_privacy_email or None,
        child_safety_email=cfg.contact_child_safety_email or None,
        support_url=cfg.contact_support_url or None,
    )


@auth_router.get("/providers", summary="Sign-in methods enabled on this server")
async def get_providers(container: Container) -> s.AuthProviders:
    phone = container.phone_enabled()
    return s.AuthProviders(
        email_password=True,
        apple=container.provider_enabled(AuthProvider.APPLE),
        google=container.provider_enabled(AuthProvider.GOOGLE),
        phone=phone,
        phone_regions=list(container.settings.sms_allowed_regions) if phone else [],
    )


@auth_router.post(
    "/phone/code",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send a one-time SMS code to sign in or sign up (same answer for every number)",
    responses={404: _P},
)
async def request_phone_code(
    body: s.PhoneCodeRequest,
    request: Request,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> s.PhoneCodeSent:
    issued = await SignInMethods(service).request_phone_code(
        _info(request, container), body.phone, body.region
    )
    _flush_sms(background, service, container)
    return _code_sent(issued)


@auth_router.post(
    "/phone/verify",
    summary="Verify the SMS code: signs in, or creates the account if the number is new",
    responses={400: _P, 403: _P, 404: _P, 409: _P},
)
async def verify_phone(
    body: s.PhoneVerifyRequest,
    request: Request,
    response: Response,
    service: Service,
    container: Container,
) -> s.AuthResult:
    info = _info(request, container)
    issued = await SignInMethods(service).verify_phone(
        info,
        body.phone,
        body.region,
        body.code,
        [(d.kind, d.version) for d in body.accepted_documents],
    )
    return _auth_result(issued, info, response, container)


@auth_router.post(
    "/register",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Register with email + password (same answer whether or not the email exists)",
)
async def register(
    body: s.RegisterRequest,
    request: Request,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> s.Accepted:
    await service.register(
        _info(request, container),
        body.email,
        body.password,
        [(d.kind, d.version) for d in body.accepted_documents],
    )
    _flush_emails(background, service, container)
    return s.Accepted()


@auth_router.post(
    "/email/verify",
    summary="Verify the email with a one-time code and sign in",
    responses={400: _P},
)
async def verify_email(
    body: s.VerifyEmailRequest,
    request: Request,
    response: Response,
    service: Service,
    container: Container,
) -> s.AuthResult:
    info = _info(request, container)
    issued = await service.verify_email(info, body.email, body.code, body.password)
    return _auth_result(issued, info, response, container)


@auth_router.post(
    "/email/resend", status_code=status.HTTP_202_ACCEPTED, summary="Resend the verification code"
)
async def resend_verification(
    body: s.EmailRequest,
    request: Request,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> s.Accepted:
    await service.resend_verification(_info(request, container), body.email)
    _flush_emails(background, service, container)
    return s.Accepted()


@auth_router.post("/login", summary="Sign in with email + password", responses={401: _P, 403: _P})
async def login(
    body: s.LoginRequest,
    request: Request,
    response: Response,
    service: Service,
    container: Container,
) -> s.AuthResult:
    info = _info(request, container)
    issued = await service.login(info, body.email, body.password)
    return _auth_result(issued, info, response, container)


@auth_router.post(
    "/refresh",
    summary="Rotate the refresh token (body on native, HttpOnly cookie on web)",
    responses={401: _P, 403: _P, 409: _P},
)
async def refresh(
    request: Request,
    response: Response,
    service: Service,
    container: Container,
    body: s.RefreshRequest | None = None,
) -> s.AuthResult:
    info = _info(request, container)
    token = _refresh_source(request, body.refresh_token if body else None, container)
    issued = await service.refresh(info, token)
    return _auth_result(issued, info, response, container)


@auth_router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke the current session (idempotent; clears the web cookie)",
    responses={403: _P},
)
async def logout(
    request: Request,
    response: Response,
    service: Service,
    container: Container,
    body: s.LogoutRequest | None = None,
) -> None:
    token = _refresh_source(request, body.refresh_token if body else None, container)
    session_id = None
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        try:  # an expired/invalid access token is fine: logout stays idempotent
            session_id = container.tokens.verify(
                header[7:].strip(), container.clock.now()
            ).session_id
        except Exception:
            session_id = None
    await service.logout(token, session_id)
    cookies.clear_refresh_cookie(response, container.settings)


@auth_router.post(
    "/password/forgot",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send a password reset code (same answer whether or not the email exists)",
)
async def forgot_password(
    body: s.EmailRequest,
    request: Request,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> s.Accepted:
    await service.forgot_password(_info(request, container), body.email)
    _flush_emails(background, service, container)
    return s.Accepted()


@auth_router.post(
    "/password/reset",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Reset the password with a one-time code (revokes every session)",
    responses={400: _P},
)
async def reset_password(
    body: s.ResetPasswordRequest,
    request: Request,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> None:
    await service.reset_password(
        _info(request, container), body.email, body.code, body.new_password
    )
    _flush_emails(background, service, container)


@auth_router.post("/oidc/nonce", summary="Single-use nonce for Apple/Google sign-in")
async def create_oidc_nonce(
    request: Request, service: Service, container: Container
) -> s.OidcNonce:
    issued = await service.create_nonce(_info(request, container))
    return s.OidcNonce(nonce=issued.nonce, expires_at=issued.expires_at)


@auth_router.post(
    "/oidc/{provider}",
    summary="Sign in with an Apple/Google ID token (never auto-links by email)",
    responses={401: _P, 403: _P, 404: _P, 409: _P},
)
async def oidc_sign_in(
    provider: s.AuthProvider,
    body: s.OidcSignInRequest,
    request: Request,
    response: Response,
    service: Service,
    container: Container,
) -> s.AuthResult:
    info = _info(request, container)
    issued = await service.oidc_sign_in(
        info,
        provider,
        OidcRequest(
            body.id_token, body.nonce, [(d.kind, d.version) for d in body.accepted_documents]
        ),
    )
    return _auth_result(issued, info, response, container)


# ------------------------------------------------------------------------------ account
@account_router.get("", summary="The authenticated account and its pending requirements")
async def get_account(auth: Caller, service: Service) -> s.Account:
    return to_account(await service.snapshot(auth.account))


@account_router.post(
    "/email/verification",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Resend the verification code to the account email",
)
async def request_email_verification(
    auth: Caller, background: BackgroundTasks, service: Service, container: Container
) -> s.Accepted:
    await service.request_email_verification(auth)
    _flush_emails(background, service, container)
    return s.Accepted()


@account_router.put(
    "/age",
    summary="Declare the birth date (18+). Declared, not verified.",
    responses={403: _P, 409: _P},
)
async def declare_age(body: s.DeclareAgeRequest, auth: Caller, service: Service) -> s.Account:
    return to_account(await service.declare_age(auth, body.birth_date, body.confirms_adult))


@account_router.put(
    "/consents", summary="Accept documents or grant/withdraw optional consents", responses={409: _P}
)
async def update_consents(body: s.ConsentsUpdate, auth: Caller, service: Service) -> s.Account:
    changes = [ConsentChange(d.kind, d.version, d.granted) for d in body.decisions]
    return to_account(await service.update_consents(auth, changes))


@account_router.get("/consents/history", summary="My consent records, newest first")
async def get_consent_history(
    auth: Caller,
    service: Service,
    cursor: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> s.ConsentHistory:
    return to_consent_history(*await service.consent_history(auth.account.id, cursor, limit))


@account_router.put(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change the password (revokes the other sessions)",
    responses={409: _P},
)
async def change_password(
    body: s.ChangePasswordRequest,
    auth: Caller,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> None:
    await service.change_password(auth, body.current_password, body.new_password)
    _flush_emails(background, service, container)


@account_router.get("/sessions", summary="Active sessions of the account")
async def list_sessions(auth: Caller, service: Service) -> s.SessionList:
    return to_session_list(await service.list_sessions(auth))


@account_router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke one of the account's sessions",
    responses={404: _P},
)
async def revoke_session(session_id: UUID, auth: Caller, service: Service) -> None:
    await service.revoke_session(auth, session_id)


@account_router.post(
    "/sessions/revoke-others",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke every session except the current one",
)
async def revoke_other_sessions(auth: Caller, service: Service) -> None:
    await service.revoke_other_sessions(auth)


@account_router.post(
    "/identities/{provider}",
    summary="Explicitly link an Apple/Google identity to this account",
    responses={404: _P, 409: _P},
)
async def link_identity(
    provider: s.AuthProvider, body: s.OidcLinkRequest, auth: Caller, service: Service
) -> s.Account:
    snapshot = await service.link_identity(auth, provider, OidcRequest(body.id_token, body.nonce))
    return to_account(snapshot)


@account_router.delete(
    "/identities/{provider}",
    summary="Unlink an identity (never the last sign-in method)",
    responses={404: _P, 409: _P},
)
async def unlink_identity(provider: s.AuthProvider, auth: Caller, service: Service) -> s.Account:
    return to_account(await service.unlink_identity(auth, provider))


@account_router.post(
    "/phone/code",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send an SMS code to link or change this account's number",
    responses={404: _P},
)
async def request_link_phone_code(
    body: s.PhoneCodeRequest,
    auth: Caller,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> s.PhoneCodeSent:
    issued = await SignInMethods(service).request_link_phone_code(auth, body.phone, body.region)
    _flush_sms(background, service, container)
    return _code_sent(issued)


@account_router.put(
    "/phone",
    summary="Link (or replace) the number with its SMS code. Never moves it from another account",
    responses={400: _P, 404: _P, 409: _P},
)
async def link_phone(body: s.PhoneLinkRequest, auth: Caller, service: Service) -> s.Account:
    snapshot = await SignInMethods(service).link_phone(auth, body.phone, body.region, body.code)
    return to_account(snapshot)


@account_router.delete(
    "/phone",
    summary="Remove the number (never the last sign-in method)",
    responses={404: _P, 409: _P},
)
async def unlink_phone(auth: Caller, service: Service) -> s.Account:
    return to_account(await SignInMethods(service).unlink_phone(auth))


@account_router.post(
    "/email/code",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send a code to add an email address to this account",
    responses={409: _P},
)
async def request_add_email_code(
    body: s.EmailRequest,
    auth: Caller,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> s.Accepted:
    await SignInMethods(service).request_add_email_code(auth, body.email)
    _flush_emails(background, service, container)
    return s.Accepted()


@account_router.put(
    "/email",
    summary="Add the email with its code (and a password if the account has none)",
    responses={400: _P, 409: _P},
)
async def add_email(body: s.AddEmailRequest, auth: Caller, service: Service) -> s.Account:
    snapshot = await SignInMethods(service).add_email(auth, body.email, body.code, body.password)
    return to_account(snapshot)


@account_router.post(
    "/password/setup",
    summary="Create a first password (verified email, no password yet, recent sign-in)",
    responses={409: _P},
)
async def set_password(
    body: s.SetPasswordRequest,
    auth: Caller,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> s.Account:
    snapshot = await SignInMethods(service).set_password(auth, body.new_password)
    _flush_emails(background, service, container)
    return to_account(snapshot)


@account_router.post(
    "/password/removal",
    summary="Remove the password (only if another sign-in method remains)",
    responses={400: _P, 409: _P},
)
async def remove_password(
    body: s.RemovePasswordRequest, auth: Caller, service: Service
) -> s.Account:
    return to_account(await SignInMethods(service).remove_password(auth, body.current_password))


@account_router.post(
    "/deletion",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Delete the account: revokes access and erases identity data (see policy)",
)
async def delete_account(
    body: s.DeleteAccountRequest,
    auth: Caller,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> s.AccountDeleted:
    outcome = await service.delete_account(auth, body.password)
    _flush_emails(background, service, container)
    return s.AccountDeleted(
        storage_cleanup_pending=outcome.storage_pending, receipt_token=outcome.receipt_token
    )


# ------------------------------------------------------------------------------ public deletion
@deletion_router.post(
    "/requests",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ask for a code to delete an account (same answer for every email/number)",
)
async def request_deletion_code(
    body: s.DeletionCodeRequest,
    request: Request,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> s.Accepted:
    info = _info(request, container)
    flow = WebDeletion(service)
    if body.email is not None:
        await flow.request_by_email(info, body.email)
    else:
        await flow.request_by_phone(info, body.phone or "", body.region)
    _flush_emails(background, service, container)
    _flush_sms(background, service, container)
    return s.Accepted()


@deletion_router.post(
    "/confirm",
    summary="Delete the account with the code (same deletion as in the app)",
    responses={400: _P},
)
async def confirm_deletion(
    body: s.DeletionConfirmRequest,
    request: Request,
    background: BackgroundTasks,
    service: Service,
    container: Container,
) -> s.DeletionResult:
    info = _info(request, container)
    flow = WebDeletion(service)
    if body.email is not None:
        outcome = await flow.confirm_by_email(info, body.email, body.code)
    else:
        outcome = await flow.confirm_by_phone(info, body.phone or "", body.region, body.code)
    _flush_emails(background, service, container)
    return s.DeletionResult(
        receipt_token=outcome.receipt_token,
        status=(
            s.DeletionStatus.STORAGE_PENDING
            if outcome.storage_pending
            else s.DeletionStatus.COMPLETED
        ),
    )


@deletion_router.post(
    "/status", summary="Status of a deletion by its receipt token", responses={404: _P}
)
async def get_deletion_status(
    body: s.DeletionStatusRequest, request: Request, service: Service, container: Container
) -> s.DeletionStatusResult:
    state = await service.deletion_status(_info(request, container), body.receipt_token)
    return s.DeletionStatusResult(status=state.status, deleted_at=state.deleted_at)
