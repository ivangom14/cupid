"""SMS texts (Phase 14B). Short (one GSM-7/UCS-2 segment), no links, never the code in logs.

The code is on its own line after a fixed phrase so iOS ("De Mensajes") and Android keyboards
offer it as one-time-code autofill.
"""

from cupid_api.modules.identity.application.ports import OutboundSms


def phone_code(to: str, code: str, minutes: int, sender: str) -> OutboundSms:
    body = (
        f"Tu código de {sender} es {code}. Caduca en {minutes} min. "
        "No lo compartas con nadie: nunca te lo pediremos."
    )
    return OutboundSms(to=to, body=body, kind="phone_code")


def account_deletion_code(to: str, code: str, minutes: int, sender: str) -> OutboundSms:
    body = (
        f"Tu código de {sender} para ELIMINAR tu cuenta es {code}. Caduca en {minutes} min. "
        "Si no lo has pedido, ignóralo."
    )
    return OutboundSms(to=to, body=body, kind="account_deletion_code")
