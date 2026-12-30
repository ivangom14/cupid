// Fase 10: reputación, niveles, insignias y clasificación de Cupidos. Los tipos de la API salen de
// `contracts` (no se duplican); aquí solo el error tipado, los textos en español y utilidades puras.
// Sin porcentajes ni puntuaciones: el servidor nunca los envía y la app no los inventa.
import type {
  BadgeView,
  LevelId,
  LevelRequirement,
  MessageKey,
  MyReputation,
  RankingStatus,
  ReputationErrorCode,
  Tier,
} from '@/contracts/api.generated';

export type {
  BadgeCatalog,
  BadgeCategory,
  BadgeView,
  EarnedBadge,
  Feedback,
  LevelId,
  LevelRequirement,
  MyReputation,
  PublicCupidReputation,
  RankingEntry,
  RankingPage,
  RankingStatus,
  RecommendationFeedbackView,
  ReputationHistory,
} from '@/contracts/api.generated';

export type ReputationFailureCode = ReputationErrorCode;

/** Error tipado: nunca lleva el texto del servidor (`detail`). */
export class ReputationError extends Error {
  constructor(
    readonly code: ReputationFailureCode,
    readonly retryAfterSeconds: number | null = null,
  ) {
    super(code);
    this.name = 'ReputationError';
  }
}

export const LEVELS: Record<LevelId, { name: string; description: string }> = {
  1: {
    name: 'Nuevo Cupido',
    description: 'Estás empezando: tus primeras recomendaciones cuentan.',
  },
  2: {
    name: 'Cupido en prácticas',
    description: 'Tus recomendaciones empiezan a dar sus primeros resultados.',
  },
  3: {
    name: 'Cupido destacado',
    description: 'Tus recomendaciones acaban en conexiones con buena calidad.',
  },
  4: {
    name: 'Cupido experto',
    description: 'Has demostrado criterio de forma repetida.',
  },
  5: {
    name: 'Cupido de confianza',
    description: 'Calidad y constancia mantenidas en el tiempo.',
  },
  6: {
    name: 'Cupido referente',
    description: 'Una trayectoria amplia y muy cuidada.',
  },
};
export const LEVEL_COUNT = 6;

export const TIER_LABEL: Record<Tier, string> = {
  building: 'En construcción',
  good: 'Buena',
  high: 'Alta',
  very_high: 'Muy alta',
  excellent: 'Excelente',
};

export const MESSAGES: Record<MessageKey, string> = {
  getting_started: 'Tus primeras recomendaciones cuidadas abrirán tu camino.',
  connections_growing: 'Tus recomendaciones están generando conexiones.',
  near_badge: 'Estás cerca de conseguir una nueva insignia.',
  keep_quality: 'Mantén la calidad de tus recomendaciones para avanzar.',
  paused: 'Tu reputación está en pausa mientras tu cuenta tenga una medida activa.',
};

/** Textos de requisito (R3: dicen qué cuenta de verdad; una «recomendación» es un «¡Flechazo!» tuyo
 * que ayudó a que la pareja recibiera la propuesta en «Para ti»). */
export const REQUIREMENT_LABEL: Record<LevelRequirement['id'], string> = {
  recommendations: 'Flechazos tuyos que llegan a «Para ti»',
  connections: 'Conexiones (aceptación mutua)',
  months: 'Meses distintos con conexiones',
  quality: 'Acierto de tus recomendaciones',
  conversations: 'Conexiones que van a más',
};

/** Tramo de calidad tal como se muestra en la tarjeta pública (R3: «sello» solo es la recompensa). */
export function qualityLabel(tier: Tier): string {
  return `Calidad: ${TIER_LABEL[tier]}`;
}

/**
 * Nivel desde el que se puede entrar en la clasificación (`rep-1`, ADR 0025 §6: nivel ≥ Cupido
 * destacado y ≥ 10 resultados). Solo para explicarlo; la elegibilidad la decide el servidor.
 */
export const RANKING_MIN_LEVEL: LevelId = 3;
export const RANKING_MIN_RESULTS = 10;

/** Lo último que el Cupido ya vio en «Logros» (local, por cuenta): base de las novedades. */
export interface SeenSnapshot {
  level: LevelId;
  nextLevel: LevelId | null;
  badges: string[];
  met: string[];
}

export function snapshotOf(r: MyReputation): SeenSnapshot {
  return {
    level: r.level,
    nextLevel: r.progress.nextLevel,
    badges: r.recentBadges.map((b) => b.id),
    met: r.progress.requirements.filter((q) => q.met).map((q) => q.id),
  };
}

export interface Novelties {
  /** Nivel nuevo alcanzado desde la última visita (solo subidas). */
  levelUp: LevelId | null;
  /** Insignias conseguidas desde la última visita. */
  badges: string[];
  /** Índices de segmentos del anillo recién cumplidos (mismo nivel objetivo). */
  freshSegments: number[];
}

export const NO_NOVELTIES: Novelties = { levelUp: null, badges: [], freshSegments: [] };

/**
 * Novedades frente a lo ya visto. Sin instantánea previa (primera visita o dispositivo nuevo) no hay
 * nada que celebrar: no se inventan hitos ya vividos. Una bajada nunca se anuncia.
 */
export function noveltiesSince(prev: SeenSnapshot | null, r: MyReputation): Novelties {
  if (!prev) return NO_NOVELTIES;
  const levelUp = r.level > prev.level ? r.level : null;
  const badges = r.recentBadges.map((b) => b.id).filter((id) => !prev.badges.includes(id));
  const sameGoal = levelUp === null && prev.nextLevel === r.progress.nextLevel;
  const freshSegments = sameGoal
    ? r.progress.requirements.flatMap((q, i) => (q.met && !prev.met.includes(q.id) ? [i] : []))
    : [];
  return { levelUp, badges, freshSegments };
}

export interface RingSegment {
  id: LevelRequirement['id'] | 'top';
  met: boolean;
  /** 0–1: avance visible del segmento (los requisitos sin cifras son 0 o 1). */
  fraction: number;
}

/** Un segmento por requisito del siguiente nivel; en el nivel más alto, un anillo completo. */
export function ringSegments(progress: MyReputation['progress']): RingSegment[] {
  if (progress.nextLevel === null) return [{ id: 'top', met: true, fraction: 1 }];
  return progress.requirements.map((r) => {
    const numeric = typeof r.current === 'number' && typeof r.target === 'number' && r.target > 0;
    const fraction = r.met
      ? 1
      : numeric
        ? Math.min(1, (r.current as number) / (r.target as number))
        : 0;
    return { id: r.id, met: r.met, fraction };
  });
}

/** «2 de 4 requisitos cumplidos» (texto accesible del anillo; sin porcentajes visibles). */
export function ringText(progress: MyReputation['progress']): string {
  if (progress.nextLevel === null) return 'Has llegado al nivel más alto';
  const met = progress.requirements.filter((r) => r.met).length;
  return `${met} de ${progress.requirements.length} requisitos cumplidos para ${LEVELS[progress.nextLevel].name}`;
}

/** La siguiente insignia: la pendiente con más avance visible o, si no hay, la primera pendiente. */
export function nextBadge(badges: readonly BadgeView[]): BadgeView | undefined {
  const pending = badges.filter((b) => !b.earned);
  const withProgress = pending
    .filter((b) => typeof b.progress === 'number')
    .sort((a, b) => (b.progress ?? 0) - (a.progress ?? 0));
  return withProgress[0] ?? pending[0];
}

/** Insignias conseguidas, de la más reciente a la más antigua. */
export function earnedBadges(badges: readonly BadgeView[]): BadgeView[] {
  return badges
    .filter((b) => b.earned)
    .sort((a, b) => (b.earnedAt ?? '').localeCompare(a.earnedAt ?? ''));
}

/** «Ana», «Ana y Luis», «Ana, Luis y Eva». */
export function joinNames(names: readonly string[]): string {
  if (names.length <= 1) return names[0] ?? '';
  return `${names.slice(0, -1).join(', ')} y ${names[names.length - 1]}`;
}

/** Solo las subidas se anuncian en «Logros» (una bajada nunca se destaca). */
export function riseLabel(delta: number | null | undefined): string | null {
  if (!delta || delta <= 0) return null;
  return `Subes ${delta} ${delta === 1 ? 'puesto' : 'puestos'} esta semana`;
}

/** Los requisitos sin cifras (calidad, conversaciones) solo dicen «Cumplido» o «Pendiente». */
export function requirementDetail(r: LevelRequirement): string {
  if (typeof r.current === 'number' && typeof r.target === 'number') {
    return `${Math.min(r.current, r.target)} de ${r.target}`;
  }
  return r.met ? 'Cumplido' : 'Pendiente';
}

export const MISSING_LABEL: Record<RankingStatus['missing'][number], string> = {
  level: 'alcanzar el nivel mínimo',
  results: 'que más de tus recomendaciones tengan resultado',
  paused: 'que termine la medida activa en tu cuenta',
  review: 'que termine una revisión de actividad',
};

const MONTHS = [
  'enero',
  'febrero',
  'marzo',
  'abril',
  'mayo',
  'junio',
  'julio',
  'agosto',
  'septiembre',
  'octubre',
  'noviembre',
  'diciembre',
];

/** `2026-12-19T10:00:00Z` → «19 de diciembre de 2026» (solo fecha, en UTC). */
export function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return `${d.getUTCDate()} de ${MONTHS[d.getUTCMonth()]} de ${d.getUTCFullYear()}`;
}

/** `2026-12` → `{ short: 'dic', long: 'diciembre de 2026' }`. */
export function formatMonth(month: string): { short: string; long: string } {
  const [year, m] = month.split('-');
  const name = MONTHS[Number(m) - 1] ?? '';
  return { short: name.slice(0, 3), long: `${name} de ${year}` };
}

export function initialOf(name: string): string {
  return name.trim().charAt(0).toLocaleUpperCase('es');
}
