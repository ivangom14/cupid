"""Safety-centre content (Phase 8, ADR 0021): community norms, advice, help lines, emergencies.

Versioned static content in Spanish. The legal wording is a PROVISIONAL DRAFT (`draft=True`): it
needs legal review before the beta (CLAUDE.md). Nothing here is personal data and nothing depends
on the caller, so the same document is served to everybody.
"""

from dataclasses import dataclass

CONTENT_VERSION = "safety-center-1"


@dataclass(frozen=True)
class Norm:
    id: str
    title: str
    body: str


@dataclass(frozen=True)
class Tip:
    id: str
    title: str
    body: str


@dataclass(frozen=True)
class HelpLine:
    id: str
    title: str
    body: str
    phone: str | None
    emergency: bool = False


NORMS: tuple[Norm, ...] = (
    Norm(
        "respect",
        "Respeto ante todo",
        "Trata a las demás personas como te gustaría que te trataran. No se toleran los insultos, "
        "el acoso, las amenazas ni la discriminación.",
    ),
    Norm(
        "authenticity",
        "Sé auténtico",
        "Usa tu propia identidad y tus propias fotos. No te hagas pasar por otra persona ni "
        "publiques imágenes que no te pertenezcan.",
    ),
    Norm(
        "consent",
        "Consentimiento",
        "Nadie debe sentirse presionado. Si alguien no quiere continuar, se respeta su decisión "
        "al instante.",
    ),
    Norm(
        "minors",
        "Solo personas adultas",
        "cupii es solo para mayores de 18 años. Si ves algo que implique a menores, denúncialo.",
    ),
    Norm(
        "content",
        "Contenido adecuado",
        "No se admiten fotografías sexualmente explícitas, violentas o ilegales, ni datos de "
        "contacto ni enlaces en tu perfil.",
    ),
    Norm(
        "no_scams",
        "Sin estafas ni spam",
        "No pidas dinero, no promociones servicios y no intentes llevar a nadie fuera de la "
        "aplicación con engaños.",
    ),
)

TIPS: tuple[Tip, ...] = (
    Tip(
        "first_meeting",
        "Antes de quedar",
        "Conoceos antes de quedar. Queda en un lugar público y concurrido, y avisa a alguien de "
        "confianza de dónde vas a estar.",
    ),
    Tip(
        "personal_data",
        "Datos personales",
        "No compartas tu dirección, tu lugar de trabajo ni datos económicos con alguien que "
        "acabas de conocer.",
    ),
    Tip(
        "money",
        "Dinero",
        "Desconfía de cualquier petición de dinero, por urgente o emotiva que parezca.",
    ),
    Tip(
        "instincts",
        "Confía en tu intuición",
        "Si algo no te encaja, puedes bloquear o denunciar en cualquier momento: la otra persona "
        "no recibirá ningún aviso del bloqueo.",
    ),
)

HELP_LINES: tuple[HelpLine, ...] = (
    HelpLine(
        "emergencies",
        "Emergencias",
        "Si tú o alguien está en peligro inmediato, llama al 112.",
        "112",
        emergency=True,
    ),
    HelpLine(
        "gender_violence",
        "Violencia de género",
        "Servicio 016, gratuito, confidencial y 24 horas. No deja rastro en la factura.",
        "016",
    ),
    HelpLine(
        "minors_help",
        "Ayuda a la infancia y la adolescencia",
        "Teléfono ANAR de ayuda a niños y adolescentes: 900 20 20 10.",
        "900202010",
    ),
)

EMERGENCY_NOTICE = (
    "cupii no es un servicio de emergencias y no vigila las conversaciones en tiempo real. "
    "Ante un peligro inmediato, llama al 112."
)

DRAFT_NOTICE = "Texto provisional pendiente de revisión jurídica."
