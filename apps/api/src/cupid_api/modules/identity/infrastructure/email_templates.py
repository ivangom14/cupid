"""Plain-text email templates (Spanish). Codes are the only secret and are never logged."""

from cupid_api.modules.identity.application.ports import OutboundEmail

_SIGNATURE = "\n\nEl equipo de cupii"


def verification_code(to: str, code: str, minutes: int) -> OutboundEmail:
    return OutboundEmail(
        to,
        "Tu código de verificación de cupii",
        f"Tu código de verificación es: {code}\n\nCaduca en {minutes} minutos. "
        "Si no has creado una cuenta en cupii, ignora este mensaje." + _SIGNATURE,
    )


def password_reset_code(to: str, code: str, minutes: int) -> OutboundEmail:
    return OutboundEmail(
        to,
        "Recupera tu contraseña de cupii",
        f"Tu código para restablecer la contraseña es: {code}\n\nCaduca en {minutes} minutos. "
        "Si no lo has pedido tú, ignora este mensaje: tu contraseña no ha cambiado." + _SIGNATURE,
    )


def already_registered(to: str) -> OutboundEmail:
    return OutboundEmail(
        to,
        "Ya tienes una cuenta en cupii",
        "Alguien ha intentado crear una cuenta en cupii con este correo, pero ya existe una.\n\n"
        "Si has sido tú, inicia sesión o usa «¿Olvidaste tu contraseña?». "
        "Si no, puedes ignorar este mensaje." + _SIGNATURE,
    )


def password_changed(to: str) -> OutboundEmail:
    return OutboundEmail(
        to,
        "Tu contraseña de cupii ha cambiado",
        "La contraseña de tu cuenta de cupii se ha cambiado y se han cerrado tus sesiones.\n\n"
        "Si no has sido tú, restablece la contraseña cuanto antes." + _SIGNATURE,
    )


def account_deleted(to: str) -> OutboundEmail:
    return OutboundEmail(
        to,
        "Tu cuenta de cupii se ha eliminado",
        "Hemos eliminado tu cuenta de cupii: sesiones, credenciales, correo y fecha "
        "de nacimiento.\n"
        "Conservamos únicamente el registro de tus consentimientos y eventos de seguridad "
        "sin datos personales, como prueba de cumplimiento." + _SIGNATURE,
    )
