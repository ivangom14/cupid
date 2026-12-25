"""Spanish texts of every kind (ADR 0027 §8). Pure: no I/O.

In-app texts are shown inside the authenticated app; push texts may appear on a locked screen, so
they depend on the recipient's push mode. Params are codes, counts, catalog names and dates only
(`count`, `name`, `until`, `family`, `temporary`); `first_name` is NEVER stored: the dispatcher
resolves it at send time, and only for `PERSONAL` kinds in `detailed` mode.

Never in any text: message bodies, surnames, distances, photos, report contents, measure reasons,
who declined/blocked/reported, votes, counters of others or internal scores.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Any

from cupid_api.modules.notifications.domain.catalog import (
    NoticeFamily,
    NotificationKind,
    NotificationPrivacy,
    spec_of,
)

APP_NAME = "cupii"


class PushMode(StrEnum):
    DETAILED = "detailed"  # catalog names; a first name for kinds about another person
    GENERIC = "generic"  # default: nothing about anybody
    OFF = "off"  # no push at all (the in-app center still works)


@dataclass(frozen=True, slots=True)
class Text:
    title: str
    body: str


def _count(params: dict[str, Any]) -> int:
    value = params.get("count", 1)
    return value if isinstance(value, int) and value >= 1 else 1


def _name(params: dict[str, Any]) -> str:
    value = params.get("name")
    return value if isinstance(value, str) and value.strip() else ""


def _plural(n: int, one: str, many: str) -> str:
    return one if n == 1 else many.format(n=n)


def format_day(value: str | None) -> str:
    """`2026-12-31` -> `31/12/2026` (UTC date of a reward window; never a time)."""
    if not value:
        return ""
    try:
        d = date.fromisoformat(value[:10])
    except ValueError:
        return ""
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


_NOTICE: dict[NoticeFamily, Text] = {
    NoticeFamily.WARNING: Text(
        "Has recibido un aviso", "Revisa las normas de la comunidad en «Mis medidas»."
    ),
    NoticeFamily.CORRECTION: Text(
        "Te pedimos revisar tu perfil", "Consulta en «Mis medidas» qué hay que cambiar."
    ),
    NoticeFamily.CONTENT_REMOVED: Text(
        "Hemos retirado contenido de tu perfil", "Consulta el motivo general en «Mis medidas»."
    ),
    NoticeFamily.RESTRICTION: Text(
        "Hay una limitación en tu cuenta",
        "Algunas funciones están limitadas temporalmente. Detalles y apelación en «Mis medidas».",
    ),
    NoticeFamily.SUSPENSION: Text(
        "Tu cuenta está suspendida",
        "Puedes consultar la medida y apelar en «Mis medidas».",
    ),
}


def in_app_text(kind: NotificationKind | str, params: dict[str, Any]) -> Text:
    k = NotificationKind(kind)
    n = _count(params)
    name = _name(params)
    match k:
        case NotificationKind.RECOMMENDATION_NEW:
            return Text(
                _plural(n, "Tienes una nueva recomendación", "Tienes {n} recomendaciones nuevas"),
                "La comunidad cree que podéis encajar. Míralo en «Para ti».",
            )
        case NotificationKind.MATCH_NEW:
            return Text("Tienes una nueva conexión", "Los dos habéis dicho «Me interesa».")
        case NotificationKind.CHAT_MESSAGE:
            return Text(
                _plural(n, "Tienes un mensaje nuevo", "Tienes {n} mensajes nuevos"),
                "Ábrelo en «Mensajes».",
            )
        case NotificationKind.CUPID_IMPACT:
            return Text(
                _plural(
                    n,
                    "Una pareja que recomendaste ha conectado",
                    "{n} parejas que recomendaste han conectado",
                ),
                "Tu buen ojo está dando resultado. Míralo en «Mi impacto».",
            )
        case NotificationKind.REPUTATION_LEVEL_UP:
            return Text(
                f"Has subido a «{name}»" if name else "Has subido de nivel",
                "Consulta tu progreso en «Mi reputación».",
            )
        case NotificationKind.REPUTATION_BADGE:
            if n > 1:
                return Text(f"Has conseguido {n} insignias nuevas", "Míralas en «Insignias».")
            return Text(
                f"Has conseguido la insignia «{name}»" if name else "Has conseguido una insignia",
                "Míralas en «Insignias».",
            )
        case NotificationKind.REPUTATION_RANKING_TOP:
            return Text(
                "Estás entre los primeros de la clasificación", "Consulta tu posición en «Ranking»."
            )
        case NotificationKind.REWARD_UNLOCKED:
            if n > 1:
                return Text(f"Has desbloqueado {n} recompensas", "Míralas en «Recompensas».")
            until = format_day(params.get("until"))
            body = f"Está activa hasta el {until}." if until else "Míralo en «Recompensas»."
            return Text(f"Has desbloqueado «{name}»" if name else "Nueva recompensa", body)
        case NotificationKind.REWARD_EXPIRING:
            until = format_day(params.get("until"))
            return Text(
                f"«{name}» termina pronto" if name else "Una recompensa termina pronto",
                f"Estará activa hasta el {until}." if until else "Míralo en «Recompensas».",
            )
        case NotificationKind.REWARD_REVOKED:
            return Text(
                f"Se ha retirado «{name}»" if name else "Se ha retirado una recompensa",
                "Consulta el motivo general en «Recompensas».",
            )
        case NotificationKind.ACCOUNT_NEW_LOGIN:
            return Text(
                "Nuevo inicio de sesión en tu cuenta",
                "Si no has sido tú, cambia tu contraseña y cierra las demás sesiones.",
            )
        case NotificationKind.ACCOUNT_PASSWORD_CHANGED:
            return Text(
                "Tu contraseña se ha cambiado",
                "Si no has sido tú, recupera tu cuenta cuanto antes.",
            )
        case NotificationKind.ACCOUNT_SESSIONS_REVOKED:
            return Text(
                "Se han cerrado tus otras sesiones",
                "Solo sigue abierta la sesión desde la que lo pediste.",
            )
        case NotificationKind.ACCOUNT_SESSION_PROTECTED:
            return Text(
                "Hemos cerrado una sesión por seguridad",
                "Detectamos un uso anómalo de una sesión. Revisa tus sesiones abiertas.",
            )
        case NotificationKind.MODERATION_NOTICE:
            family = params.get("family")
            try:
                return _NOTICE[NoticeFamily(str(family))]
            except (ValueError, KeyError):
                return Text("Hay un aviso sobre tu cuenta", "Consúltalo en «Mis medidas».")
        case NotificationKind.MODERATION_APPEAL_RESOLVED:
            return Text("Hemos revisado tu apelación", "Consulta la resolución en «Mis medidas».")
    raise AssertionError(k)  # pragma: no cover - exhaustive


def push_text(
    kind: NotificationKind | str,
    params: dict[str, Any],
    mode: PushMode,
    first_name: str | None = None,
) -> Text | None:
    """The lock-screen text, or None if no push may be sent in this mode."""
    if mode == PushMode.OFF:
        return None
    k = NotificationKind(kind)
    spec = spec_of(k)
    if spec.privacy == NotificationPrivacy.ACCOUNT:
        # Never details on a locked screen (no measure, no reason, no device data).
        generic = (
            "Hay un aviso de seguridad en tu cuenta"
            if k.value.startswith("account.")
            else "Hay un aviso sobre tu cuenta"
        )
        return Text(APP_NAME, f"{generic}. Ábrelo en {APP_NAME}.")
    n = _count(params)
    person = (first_name or "").strip()[:40] if mode == PushMode.DETAILED else ""
    match k:
        case NotificationKind.CHAT_MESSAGE:
            if person:
                return Text(
                    APP_NAME,
                    _plural(n, f"{person} te ha escrito", f"{person}: {{n}} mensajes nuevos"),
                )
            return Text(
                APP_NAME, _plural(n, "Tienes un mensaje nuevo", "Tienes {n} mensajes nuevos")
            )
        case NotificationKind.MATCH_NEW:
            return Text(
                APP_NAME, f"Has conectado con {person}" if person else "Tienes una nueva conexión"
            )
        case NotificationKind.RECOMMENDATION_NEW:
            # Never a name: a pending recommendation is not a connection.
            return Text(
                APP_NAME,
                _plural(n, "Tienes una nueva recomendación", "Tienes {n} recomendaciones nuevas"),
            )
        case _:
            # Cupid, achievements and rewards stay neutral on the lock screen in every mode: their
            # titles reveal the Cupid role. «Detailed» only adds first names to chat and
            # connections (review C-12). The full text is in the center.
            return Text(APP_NAME, _generic_line(k))


def _generic_line(kind: NotificationKind) -> str:
    """Neutral kinds in `generic` mode: no catalog names either (they reveal the Cupid role)."""
    return {
        NotificationKind.CUPID_IMPACT: "Hay novedades de tu actividad",
        NotificationKind.REPUTATION_LEVEL_UP: "Hay novedades de tu actividad",
        NotificationKind.REPUTATION_BADGE: "Hay novedades de tu actividad",
        NotificationKind.REPUTATION_RANKING_TOP: "Hay novedades de tu actividad",
        NotificationKind.REWARD_UNLOCKED: "Hay novedades en tus recompensas",
        NotificationKind.REWARD_EXPIRING: "Hay novedades en tus recompensas",
        NotificationKind.REWARD_REVOKED: "Hay novedades en tus recompensas",
    }.get(kind, f"Tienes novedades en {APP_NAME}")
