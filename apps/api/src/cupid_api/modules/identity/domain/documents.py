"""Legal documents and consents (PROVISIONAL texts pending legal review; Phase 3)."""

from dataclasses import dataclass

from cupid_api.modules.identity.domain.errors import AuthError
from cupid_api.modules.identity.domain.vocabulary import AuthErrorCode, ConsentKind

DOCUMENT_VERSION = "2026-12-dev"


@dataclass(frozen=True, slots=True)
class DocumentDef:
    kind: ConsentKind
    title: str
    summary: str
    required: bool
    version: str = DOCUMENT_VERSION
    provisional: bool = True


DOCUMENTS: tuple[DocumentDef, ...] = (
    DocumentDef(
        ConsentKind.TERMS_OF_USE,
        "Condiciones de uso",
        "Reglas básicas para usar cupii de forma respetuosa y segura. Texto provisional.",
        required=True,
    ),
    DocumentDef(
        ConsentKind.PRIVACY_NOTICE,
        "Aviso de privacidad",
        "Qué datos tratamos, para qué y cuáles son tus derechos. Texto provisional.",
        required=True,
    ),
    DocumentDef(
        ConsentKind.ADULT_DECLARATION,
        "Declaración de mayoría de edad",
        "Declaras tener al menos 18 años. Se registra al indicar tu fecha de nacimiento.",
        required=True,
    ),
    DocumentDef(
        ConsentKind.SENSITIVE_PROFILE_DATA,
        "Datos sensibles del perfil",
        "Consentimiento explícito y opcional para tratar datos que revelan orientación sexual.",
        required=False,
    ),
    DocumentDef(
        ConsentKind.MARKETING_EMAILS,
        "Novedades por correo",
        "Consentimiento opcional para recibir novedades. Puedes retirarlo cuando quieras.",
        required=False,
    ),
)
BY_KIND: dict[ConsentKind, DocumentDef] = {d.kind: d for d in DOCUMENTS}
# Needed before the account can use the service (adult_declaration is recorded with the age).
SIGNUP_REQUIRED: tuple[ConsentKind, ...] = (ConsentKind.TERMS_OF_USE, ConsentKind.PRIVACY_NOTICE)


def outdated() -> AuthError:
    return AuthError(
        422, AuthErrorCode.DOCUMENT_VERSION_OUTDATED, "A document version is not the current one."
    )


def check_versions(items: list[tuple[ConsentKind, str]]) -> None:
    for kind, version in items:
        if version != BY_KIND[kind].version:
            raise outdated()


def check_signup_acceptance(items: list[tuple[ConsentKind, str]]) -> dict[ConsentKind, str]:
    """Validate the documents accepted at sign-up; return the kinds to record (deduplicated).

    `adult_declaration` is ignored here: it is recorded when the age is declared.
    """
    check_versions(items)
    accepted: dict[ConsentKind, str] = {
        kind: version for kind, version in items if kind != ConsentKind.ADULT_DECLARATION
    }
    if not all(kind in accepted for kind in SIGNUP_REQUIRED):
        raise AuthError(
            422, AuthErrorCode.DOCUMENTS_REQUIRED, "The terms and the privacy notice are required."
        )
    return accepted
