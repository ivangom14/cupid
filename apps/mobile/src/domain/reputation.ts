// Fase 10: reputación, niveles, insignias y clasificación de Cupidos. Los tipos de la API salen de
// `contracts` (no se duplican); aquí solo el error tipado, los textos en español y utilidades puras.
// Sin porcentajes ni puntuaciones: el servidor nunca los envía y la app no los inventa.
import type {
  LevelId,
  LevelRequirement,
  MessageKey,
  RankingStatus,
  ReputationErrorCode,
  Tier,
  Trend,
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

export const TREND_LABEL: Record<Trend, string> = {
  rising: 'Tendencia: al alza',
  steady: 'Tendencia: estable',
  falling: 'Tendencia: en ajuste',
};

export const REQUIREMENT_LABEL: Record<LevelRequirement['id'], string> = {
  recommendations: 'Recomendaciones',
  connections: 'Conexiones (aceptación mutua)',
  months: 'Meses distintos con conexiones',
  quality: 'Calidad de tus recomendaciones',
  conversations: 'Conexiones que van a más',
};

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

/** Variación de puestos frente a ~7 días antes (positivo = sube); `null` = sin historial. */
export function deltaLabel(delta: number | null | undefined): string | null {
  if (delta === null || delta === undefined) return null;
  if (delta === 0) return 'Sin cambios';
  const n = Math.abs(delta);
  return `${delta > 0 ? 'Sube' : 'Baja'} ${n} ${n === 1 ? 'puesto' : 'puestos'}`;
}
