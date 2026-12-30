// Fase 11: recompensas de Cupido y «Descubrir Cupidos». Los tipos de la API salen de `contracts`
// (no se duplican); aquí solo los textos en español y utilidades puras. Sin puntuaciones: las
// condiciones son niveles e insignias que el Cupido ya ve.
import type {
  Benefit,
  PublicRevokeReason,
  RewardCategory,
  RewardGrantView,
  RewardKind,
  RewardRequirementView,
  RewardState,
  RewardView,
  SpotlightSection,
  SpotlightStatus,
} from '@/contracts/api.generated';
import { formatDate, LEVELS } from '@/domain/reputation';

export type {
  Benefit,
  DiscoverPage,
  DiscoverSection,
  RewardCategory,
  RewardDetail,
  RewardGrantView,
  RewardHistoryPage,
  RewardKind,
  RewardRequirementView,
  RewardsOverview,
  RewardsSeenOut,
  RewardState,
  RewardView,
  SpotlightCupid,
  SpotlightSection,
  SpotlightStatus,
} from '@/contracts/api.generated';

export const STATE_LABEL: Record<RewardState, string> = {
  locked: 'Por conseguir',
  available: 'Se activará en unos minutos',
  unlocked: 'Obtenida',
  active: 'Activa',
  inactive: 'Inactiva',
  paused: 'En pausa',
  expired: 'Caducada',
  revoked: 'Retirada',
};

export const CATEGORY_LABEL: Record<RewardCategory, string> = {
  recognition: 'Reconocimiento',
  visibility: 'Visibilidad',
  milestone: 'Hito',
};

export const KIND_LABEL: Record<RewardKind, string> = {
  permanent: 'Permanente',
  conditional: 'Condicionada a tu nivel',
  temporary: 'Temporal',
};

export const REVOKE_LABEL: Record<PublicRevokeReason, string> = {
  integrity_review: 'Retirada tras una revisión de integridad',
  technical_error: 'Retirada por un error técnico',
};

export const MARK_LABEL: Record<Extract<Benefit, `public_${string}`>, string> = {
  public_frame: 'Marco de nivel',
  public_seal: 'De confianza',
  public_ribbon: 'Calidad sostenida',
};

export const SECTION_TITLE: Record<SpotlightSection, string> = {
  featured: 'En temporada',
  rising: 'Promesas',
};

export const SPOTLIGHT_MISSING_LABEL: Record<SpotlightStatus['missing'][number], string> = {
  reward: 'tener una recompensa de visibilidad activa',
  participation: 'activar esta opción',
  paused: 'que termine la medida activa en tu cuenta',
  review: 'que termine una revisión de actividad',
  profile: 'completar tu perfil de Cupido',
};

export const PAUSED_MESSAGE =
  'Tus recompensas están en pausa mientras tu cuenta tenga una medida activa.';

/** Enfriamiento tras una revisión de integridad: neutro, sin detalles de seguridad (C-03). */
export const ON_HOLD_MESSAGE =
  'Por ahora no se desbloquean recompensas nuevas tras una revisión de tu actividad. Lo que ya tienes se mantiene.';

export function requirementText(
  r: RewardRequirementView,
  badgeName: (id: string) => string | undefined,
): string {
  if (r.kind === 'badge') {
    const name = r.badge ? badgeName(r.badge) : undefined;
    return name ? `Insignia «${name}»` : 'Una insignia concreta';
  }
  const level = r.level ? LEVELS[r.level].name : '';
  return r.kind === 'min_level'
    ? `Nivel «${level}» o superior`
    : `No haber pasado del nivel «${level}»`;
}

export function durationText(reward: RewardView): string {
  if (reward.kind === 'temporary') {
    return `Temporal: ${reward.durationDays} días desde que la consigues`;
  }
  if (reward.kind === 'conditional') return 'Activa mientras mantengas el nivel';
  return 'Permanente';
}

export function repeatableText(reward: RewardView): string {
  return reward.repeatable
    ? 'Se puede repetir: una vez por cada nivel nuevo'
    : 'Se consigue una sola vez';
}

/** `level-3` → «Por el nivel Cupido destacado»; las demás concesiones no se nombran. */
export function occurrenceText(occurrence: string): string | null {
  const level = /^level-([1-6])$/.exec(occurrence)?.[1];
  return level ? `Por el nivel ${LEVELS[Number(level) as keyof typeof LEVELS].name}` : null;
}

export function grantDates(grant: RewardGrantView): string[] {
  return [
    `Obtenida el ${formatDate(grant.unlockedAt)}`,
    grant.startsAt ? `Inicio: ${formatDate(grant.startsAt)}` : null,
    grant.endsAt
      ? `${grant.state === 'expired' ? 'Terminó' : 'Termina'} el ${formatDate(grant.endsAt)}`
      : null,
    grant.revokedAt ? `Retirada el ${formatDate(grant.revokedAt)}` : null,
  ].filter((s): s is string => s !== null);
}

/** Línea de contexto de una recompensa en el centro (fecha de fin, cómo recuperarla…). */
export function rewardHint(reward: RewardView): string | null {
  if (reward.state === 'active' && reward.current?.endsAt) {
    return `Hasta el ${formatDate(reward.current.endsAt)}`;
  }
  if (reward.state === 'inactive') {
    const level = reward.requirements.find((r) => r.kind === 'min_level')?.level;
    return level ? `Vuelve si recuperas el nivel ${LEVELS[level].name}` : null;
  }
  if (reward.state === 'expired' && reward.current?.endsAt) {
    return `Terminó el ${formatDate(reward.current.endsAt)}`;
  }
  if (reward.state === 'revoked' && reward.current?.revokeReason) {
    return REVOKE_LABEL[reward.current.revokeReason];
  }
  if (reward.state === 'locked' || reward.state === 'available') return reward.howTo;
  return null;
}

export function activeCountLabel(n: number): string {
  return n === 1 ? '1 beneficio activo' : `${n} beneficios activos`;
}

// ---------- R3 «Tu camino»: las recompensas como hitos de los niveles (sin cambiar reglas) ----------

const minLevelOf = (r: RewardView): number | undefined =>
  r.requirements.find((q) => q.kind === 'min_level')?.level ?? undefined;

/**
 * Lo que se consigue AL LLEGAR a `level`: las recompensas cuyo nivel mínimo es ese y las
 * repetibles «una vez por nivel nuevo» desde su mínimo. Las que dependen de insignias van aparte.
 */
export function perksForLevel(level: number, items: readonly RewardView[]): RewardView[] {
  return items.filter((r) => {
    if (r.requirements.some((q) => q.kind === 'badge')) return false;
    const min = minLevelOf(r);
    if (min === undefined) return false;
    return r.repeatable ? level >= min : level === min;
  });
}

/** Recompensas que se consiguen con insignias (no con un nivel concreto). */
export function badgeRewards(items: readonly RewardView[]): RewardView[] {
  return items.filter((r) => r.requirements.some((q) => q.kind === 'badge'));
}

/** Lo que el Cupido tiene ahora mismo (activas y permanentes obtenidas). */
export function ownedRewards(items: readonly RewardView[]): RewardView[] {
  return items.filter((r) => r.state === 'active' || r.state === 'unlocked');
}
