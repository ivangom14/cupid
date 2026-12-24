"""Badge catalog `badges-1` (ADR 0025 §6). The ONE file to edit to add a badge: give it a NEW stable
id, a category, an icon from the app's set (unknown icons fall back to a generic one), Spanish
copy and its conditions over backend metrics. Never rename or reuse an id.

Rules:
* Badges are granted once by the backend (`UNIQUE (cupid, badge)`), with a date.
* Granted badges are historical: changing a threshold here never removes them. Only a traceable
  revocation (operator, or automatic after votes are invalidated for fraud) does, and a revoked
  badge is never granted again automatically.
* No badge reads chat content, counts messages or rewards raw activity (votes, Flechazos).
* Conditions over hidden metrics (conversations, feedback, score) are described in words; their
  progress is never shown.
"""

from dataclasses import dataclass, field
from datetime import datetime

from cupid_api.modules.reputation.domain.levels import LevelState
from cupid_api.modules.reputation.domain.scoring import ReputationStats
from cupid_api.modules.reputation.domain.vocabulary import HIDDEN_METRICS, BadgeCategory, Metric

CATALOG_VERSION = "badges-1"


@dataclass(frozen=True, slots=True)
class BadgeDefinition:
    id: str
    category: BadgeCategory
    icon: str
    name: str
    description: str  # what it recognises
    how_to: str  # general conditions, in words (no hidden numbers)
    requires: dict[Metric, float] = field(default_factory=dict)
    rarity: int = 1  # higher = rarer; featured badges are the rarest first


CATALOG: tuple[BadgeDefinition, ...] = (
    # Experiencia
    BadgeDefinition(
        "first_connection",
        BadgeCategory.EXPERIENCE,
        "link",
        "Primera conexión",
        "Una de tus recomendaciones acabó en aceptación mutua.",
        "Consigue que dos personas que recomendaste decidan conocerse.",
        {Metric.CONNECTIONS: 1},
        rarity=1,
    ),
    BadgeDefinition(
        "five_connections",
        BadgeCategory.EXPERIENCE,
        "people",
        "Cinco conexiones",
        "Cinco de tus recomendaciones acabaron en aceptación mutua.",
        "Llega a cinco conexiones nacidas de tus recomendaciones.",
        {Metric.CONNECTIONS: 5},
        rarity=3,
    ),
    BadgeDefinition(
        "ten_connections",
        BadgeCategory.EXPERIENCE,
        "ribbon",
        "Hito de trayectoria",
        "Diez conexiones manteniendo una buena calidad.",
        "Llega a diez conexiones con una calidad de recomendación buena.",
        {Metric.CONNECTIONS: 10, Metric.SCORE: 0.10},
        rarity=5,
    ),
    # Calidad
    BadgeDefinition(
        "good_eye",
        BadgeCategory.QUALITY,
        "eye",
        "Buen ojo",
        "Acertaste desde el principio.",
        "Consigue dos conexiones entre tus cinco primeras recomendaciones con resultado.",
        {Metric.EARLY_CONNECTIONS: 2},
        rarity=4,
    ),
    BadgeDefinition(
        "sharp",
        BadgeCategory.QUALITY,
        "locate",
        "Cupido certero",
        "Tus recomendaciones tienen una trayectoria positiva.",
        "Mantén una calidad alta en tus recomendaciones con resultado.",
        {Metric.SCORE: 0.15, Metric.RESOLVED: 10},
        rarity=4,
    ),
    BadgeDefinition(
        "connector",
        BadgeCategory.QUALITY,
        "chatbubbles",
        "Conector",
        "Tus recomendaciones generan conexiones que van a más.",
        "Recomienda parejas que, tras conectar, deciden hablar entre ellas.",
        {Metric.RECIPROCAL: 3},
        rarity=4,
    ),
    BadgeDefinition(
        "well_received",
        BadgeCategory.QUALITY,
        "thumbs-up",
        "Bien valorado",
        "Las personas que conectaron gracias a ti valoraron bien la recomendación.",
        "Que varias parejas que conectaron digan que la recomendación tenía sentido.",
        {Metric.MUTUAL_FEEDBACK: 3},
        rarity=5,
    ),
    BadgeDefinition(
        "excellent_judgement",
        BadgeCategory.QUALITY,
        "diamond",
        "Excelente criterio",
        "Resultados excelentes mantenidos en el tiempo.",
        "Mantén una calidad excelente con una trayectoria amplia.",
        {Metric.SCORE: 0.23, Metric.RESOLVED: 30},
        rarity=6,
    ),
    # Constancia
    BadgeDefinition(
        "steady",
        BadgeCategory.CONSISTENCY,
        "calendar",
        "Constancia",
        "Aciertos repartidos en el tiempo.",
        "Consigue conexiones en tres meses distintos.",
        {Metric.MONTHS: 3},
        rarity=3,
    ),
    BadgeDefinition(
        "reliable",
        BadgeCategory.CONSISTENCY,
        "shield-checkmark",
        "Fiable",
        "Resultados consistentes a lo largo del tiempo.",
        "Consigue conexiones en seis meses distintos manteniendo una calidad alta.",
        {Metric.MONTHS: 6, Metric.SCORE: 0.15},
        rarity=5,
    ),
    BadgeDefinition(
        "trajectory",
        BadgeCategory.CONSISTENCY,
        "trending-up",
        "Trayectoria",
        "Reputación positiva sostenida.",
        "Mantén el nivel Cupido destacado o superior durante 90 días seguidos.",
        {Metric.SUSTAINED_DAYS: 90},
        rarity=5,
    ),
)

BY_ID: dict[str, BadgeDefinition] = {b.id: b for b in CATALOG}


def validate_catalog(catalog: tuple[BadgeDefinition, ...] = CATALOG) -> None:
    ids = [b.id for b in catalog]
    if len(ids) != len(set(ids)) or not all(b.requires for b in catalog):
        raise ValueError("invalid badge catalog")
    for b in catalog:
        if not b.id.replace("_", "").isalnum() or not b.name or not b.description:
            raise ValueError(f"invalid badge {b.id!r}")


def metrics_of(
    stats: ReputationStats, level: LevelState | None, now: datetime
) -> dict[Metric, float]:
    sustained = 0.0
    if level is not None and level.sustained_since is not None:
        sustained = max(0.0, (now - level.sustained_since).total_seconds() / 86400)
    return {
        Metric.CONNECTIONS: stats.connections,
        Metric.RECIPROCAL: stats.reciprocal,
        Metric.MUTUAL_FEEDBACK: stats.mutual_feedback,
        Metric.MONTHS: stats.months,
        Metric.SCORE: stats.score,
        Metric.RESOLVED: stats.resolved,
        Metric.EARLY_CONNECTIONS: stats.early_connections,
        Metric.SUSTAINED_DAYS: sustained,
    }


def satisfied(badge: BadgeDefinition, metrics: dict[Metric, float]) -> bool:
    return all(metrics[m] >= v for m, v in badge.requires.items())


def earned_now(metrics: dict[Metric, float]) -> list[str]:
    return [b.id for b in CATALOG if satisfied(b, metrics)]


def visible_progress(badge: BadgeDefinition, metrics: dict[Metric, float]) -> float | None:
    """Progress over VISIBLE metrics only; None if the badge depends only on hidden ones. A badge
    with any hidden metric unmet never reports more than the visible part (no leak)."""
    visible = {m: v for m, v in badge.requires.items() if m not in HIDDEN_METRICS}
    if not visible:
        return None
    return min(1.0, min(metrics[m] / v for m, v in visible.items()))


def featured(earned_ids: list[str], limit: int) -> list[str]:
    """The rarest earned badges first (stable by catalog order)."""
    order = {b.id: i for i, b in enumerate(CATALOG)}
    known = [i for i in earned_ids if i in BY_ID]
    return sorted(known, key=lambda i: (-BY_ID[i].rarity, order[i]))[:limit]


validate_catalog()
