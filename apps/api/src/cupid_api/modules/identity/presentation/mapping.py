"""Application read models -> HTTP schemas."""

from cupid_api.modules.identity.application.views import (
    AccountSnapshot,
    IssuedSession,
    SessionSnapshot,
)
from cupid_api.modules.identity.domain.documents import DOCUMENTS
from cupid_api.modules.identity.presentation import schemas as s


def to_account(a: AccountSnapshot) -> s.Account:
    return s.Account(
        id=a.id,
        email=a.email,
        email_verified=a.email_verified,
        status=a.status,
        age_status=a.age_status,
        birth_date=a.birth_date,
        requirements=a.requirements,
        consents=[
            s.ConsentState(
                kind=c.kind,
                version=c.version,
                status=c.status,
                recorded_at=c.recorded_at,
                required=c.required,
                current=c.current,
            )
            for c in a.consents
        ],
        methods=s.SignInMethods(
            password=a.has_password,
            identities=[
                s.LinkedIdentity(
                    provider=i.provider, email_hint=i.email_hint, linked_at=i.linked_at
                )
                for i in a.identities
            ],
            phone=(
                s.LinkedPhone(hint=a.phone_hint, linked_at=a.phone_linked_at)
                if a.phone_hint and a.phone_linked_at
                else None
            ),
        ),
        created_at=a.created_at,
    )


def to_auth_result(issued: IssuedSession, *, include_refresh_token: bool) -> s.AuthResult:
    return s.AuthResult(
        tokens=s.AuthTokens(
            access_token=issued.access_token,
            access_token_expires_at=issued.access_token_expires_at,
            refresh_token=issued.refresh_token if include_refresh_token else None,
            refresh_token_expires_at=issued.refresh_token_expires_at,
        ),
        account=to_account(issued.account),
    )


def to_session_list(rows: list[SessionSnapshot]) -> s.SessionList:
    return s.SessionList(
        sessions=[
            s.SessionInfo(
                id=r.id,
                current=r.current,
                client_type=r.client_type,
                device_label=r.device_label,
                created_at=r.created_at,
                last_seen_at=r.last_seen_at,
            )
            for r in rows
        ]
    )


def to_legal_documents() -> s.LegalDocuments:
    return s.LegalDocuments(
        documents=[
            s.LegalDocument(
                kind=d.kind,
                version=d.version,
                title=d.title,
                summary=d.summary,
                required=d.required,
                provisional=d.provisional,
            )
            for d in DOCUMENTS
        ]
    )
