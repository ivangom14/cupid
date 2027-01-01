"""Transactional email templates (Spanish), plain text + branded HTML (Phase 14).

Codes are the only secret and are never logged. The HTML is self-contained (inline styles, no
remote images, no tracking pixels, no links with tokens): it renders the same in Gmail, Apple
Mail and Outlook, and a client that blocks HTML still gets the full plain-text part.
Colours follow the Verbena palette of the app (`apps/mobile/src/design/tokens.ts`).
"""

from html import escape

from cupid_api.modules.identity.application.ports import OutboundEmail

_SIGNATURE = "\n\nEl equipo de cupii"
_FOOTER = (
    "Has recibido este correo porque alguien usó esta dirección en cupii. "
    "Nunca te pediremos tu contraseña ni este código por teléfono o mensaje."
)

# Verbena + Lavanda (tokens.ts): violet600, plum900, lavender100, cream50, mandarin500.
_PRIMARY = "#5B3DF5"
_INK = "#25113A"
_MUTED = "#6B5A80"
_BACKGROUND = "#F3F0FA"
_CARD = "#FFFCF7"
_ACCENT = "#FF5A2C"


def _html(title: str, paragraphs: list[str], *, code: str | None = None, note: str = "") -> str:
    blocks = "".join(
        f'<p style="margin:0 0 16px;font-size:16px;line-height:24px;color:{_INK};">{escape(p)}</p>'
        for p in paragraphs
    )
    code_block = ""
    if code is not None:
        spaced = " ".join(code)
        code_block = (
            f'<div style="margin:8px 0 24px;padding:18px 0;border-radius:16px;'
            f"background:{_BACKGROUND};text-align:center;font-family:'SFMono-Regular',Menlo,"
            f"Consolas,monospace;font-size:32px;font-weight:700;letter-spacing:6px;"
            f'color:{_PRIMARY};" aria-label="Código {escape(code)}">{escape(spaced)}</div>'
        )
    note_block = (
        f'<p style="margin:0;font-size:14px;line-height:20px;color:{_MUTED};">{escape(note)}</p>'
        if note
        else ""
    )
    return (
        '<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="color-scheme" content="light"><meta name="supported-color-schemes" '
        f'content="light"><title>{escape(title)}</title></head>'
        f'<body style="margin:0;padding:0;background:{_BACKGROUND};">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="background:{_BACKGROUND};padding:32px 16px;"><tr><td align="center">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:520px;">'
        '<tr><td style="padding:0 8px 20px;font-family:Helvetica,Arial,sans-serif;'
        f'font-size:28px;font-weight:800;letter-spacing:-0.5px;color:{_PRIMARY};">'
        f'cupii<span style="color:{_ACCENT};">.</span></td></tr>'
        f'<tr><td style="background:{_CARD};border-radius:24px;padding:32px 28px;'
        'font-family:Helvetica,Arial,sans-serif;">'
        f'<h1 style="margin:0 0 16px;font-size:22px;line-height:28px;color:{_INK};">'
        f"{escape(title)}</h1>{blocks}{code_block}{note_block}</td></tr>"
        '<tr><td style="padding:20px 8px 0;font-family:Helvetica,Arial,sans-serif;'
        f'font-size:12px;line-height:18px;color:{_MUTED};">{escape(_FOOTER)}<br>'
        "El amor es cosa de todos · cupii</td></tr>"
        "</table></td></tr></table></body></html>"
    )


def verification_code(to: str, code: str, minutes: int) -> OutboundEmail:
    title = "Confirma tu correo"
    intro = "Este es tu código para confirmar tu correo en cupii:"
    note = (
        f"Caduca en {minutes} minutos. Si no has creado una cuenta en cupii, ignora este mensaje."
    )
    return OutboundEmail(
        to,
        "Tu código de verificación de cupii",
        f"Tu código de verificación es: {code}\n\n{note}" + _SIGNATURE,
        html=_html(title, [intro], code=code, note=note),
        kind="verification_code",
    )


def password_reset_code(to: str, code: str, minutes: int) -> OutboundEmail:
    title = "Restablece tu contraseña"
    intro = "Usa este código para elegir una contraseña nueva en cupii:"
    note = (
        f"Caduca en {minutes} minutos. Si no lo has pedido tú, ignora este mensaje: "
        "tu contraseña no ha cambiado."
    )
    return OutboundEmail(
        to,
        "Recupera tu contraseña de cupii",
        f"Tu código para restablecer la contraseña es: {code}\n\n{note}" + _SIGNATURE,
        html=_html(title, [intro], code=code, note=note),
        kind="password_reset_code",
    )


def already_registered(to: str) -> OutboundEmail:
    lines = [
        "Alguien ha intentado crear una cuenta en cupii con este correo, pero ya existe una.",
        "Si has sido tú, inicia sesión o usa «¿Olvidaste tu contraseña?». "
        "Si no, puedes ignorar este mensaje.",
    ]
    return OutboundEmail(
        to,
        "Ya tienes una cuenta en cupii",
        "\n\n".join(lines) + _SIGNATURE,
        html=_html("Ya tienes una cuenta", lines),
        kind="already_registered",
    )


def password_changed(to: str) -> OutboundEmail:
    lines = [
        "La contraseña de tu cuenta de cupii se ha cambiado y se han cerrado tus sesiones.",
        "Si no has sido tú, restablece la contraseña cuanto antes.",
    ]
    return OutboundEmail(
        to,
        "Tu contraseña de cupii ha cambiado",
        "\n\n".join(lines) + _SIGNATURE,
        html=_html("Tu contraseña ha cambiado", lines),
        kind="password_changed",
    )


def account_deleted(to: str) -> OutboundEmail:
    lines = [
        "Hemos eliminado tu cuenta de cupii: sesiones, credenciales, correo y fecha de nacimiento.",
        "Conservamos únicamente el registro de tus consentimientos y eventos de seguridad "
        "sin datos personales, como prueba de cumplimiento.",
    ]
    return OutboundEmail(
        to,
        "Tu cuenta de cupii se ha eliminado",
        "\n".join(lines) + _SIGNATURE,
        html=_html("Tu cuenta se ha eliminado", lines),
        kind="account_deleted",
    )


def account_deletion_code(to: str, code: str, minutes: int) -> OutboundEmail:
    title = "Confirma la eliminación de tu cuenta"
    intro = "Este es tu código para eliminar tu cuenta de cupii desde la web:"
    note = (
        f"Caduca en {minutes} minutos. La eliminación es definitiva. Si no la has pedido tú, "
        "ignora este mensaje: tu cuenta no cambia."
    )
    return OutboundEmail(
        to,
        "Código para eliminar tu cuenta de cupii",
        f"Tu código para eliminar la cuenta es: {code}\n\n{note}" + _SIGNATURE,
        html=_html(title, [intro], code=code, note=note),
        kind="account_deletion_code",
    )
