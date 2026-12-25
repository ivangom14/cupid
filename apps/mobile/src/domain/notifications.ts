// Dominio puro de las notificaciones (Fase 12): destinos validados, datos de un push, textos de
// interfaz y tiempo relativo. Los tipos salen SOLO del contrato generado.
import type {
  NotificationCategory,
  NotificationErrorCode,
  NotificationIcon,
  NotificationKind,
  NotificationTarget,
  NotificationTargetKind,
  PushMode,
} from '@/contracts/api.generated';

import type { Role } from './types';

export type {
  CategoryPreference,
  CategoryPreferenceIn,
  DeviceList,
  DevicePlatform,
  DeviceRegistrationIn,
  DeviceUpdateIn,
  DeviceView,
  NotificationCategory,
  NotificationIcon,
  NotificationKind,
  NotificationPage,
  NotificationPreferences,
  NotificationPreferencesIn,
  NotificationTarget,
  NotificationTargetKind,
  NotificationView,
  PushMode,
  PushPermission,
  QuietHoursView,
  ReadAllOut,
  UnreadCount,
} from '@/contracts/api.generated';

export class NotificationsError extends Error {
  constructor(
    readonly code: NotificationErrorCode,
    readonly retryAfterSeconds: number | null = null,
  ) {
    super(code);
    this.name = 'NotificationsError';
  }
}

// --- destinos -------------------------------------------------------------------------------------

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const REWARD_ID = /^[a-z_]{1,40}$/;

type Route =
  | '/recommendations'
  | `/connections/${string}`
  | `/chat/${string}`
  | '/profile'
  | '/reputation'
  | '/reputation/badges'
  | '/reputation/ranking'
  | '/rewards'
  | `/rewards/${string}`
  | '/account/sessions'
  | '/account'
  | '/safety/measures';

export type NotificationRoute = Route;

/**
 * Un destino interno a UNA ruta propia. El servidor nunca manda rutas ni URLs: el `ref` se valida
 * (uuid o id de catálogo) y, si algo no encaja (o el rol no tiene la pestaña), no se navega.
 */
export function targetRoute(
  target: { kind: string; ref?: string | null },
  roles: readonly Role[],
): Route | null {
  const ref = typeof target.ref === 'string' ? target.ref : null;
  const cupid = roles.includes('cupid');
  switch (target.kind as NotificationTargetKind) {
    case 'for_you':
      return roles.includes('candidate') ? '/recommendations' : null;
    case 'connection':
      return ref && UUID.test(ref) ? `/connections/${ref}` : null;
    case 'conversation':
      return ref && UUID.test(ref) ? `/chat/${ref}` : null;
    case 'cupid_activity':
      // «Mi actividad como Cupido» vive en el Perfil.
      return cupid ? '/profile' : null;
    case 'reputation':
      return cupid ? '/reputation' : null;
    case 'badges':
      return '/reputation/badges';
    case 'ranking':
      return '/reputation/ranking';
    case 'rewards':
      return '/rewards';
    case 'reward':
      return ref && REWARD_ID.test(ref) ? `/rewards/${ref}` : null;
    case 'account_sessions':
      return '/account/sessions';
    case 'account_security':
      return '/account';
    case 'safety_measures':
      return '/safety/measures';
    default:
      return null;
  }
}

// --- datos de un push -----------------------------------------------------------------------------

const KINDS: Record<NotificationKind, true> = {
  'recommendation.new': true,
  'match.new': true,
  'chat.message': true,
  'cupid.impact': true,
  'reputation.level_up': true,
  'reputation.badge': true,
  'reputation.ranking_top': true,
  'reward.unlocked': true,
  'reward.expiring': true,
  'reward.revoked': true,
  'account.new_login': true,
  'account.password_changed': true,
  'account.sessions_revoked': true,
  'account.session_protected': true,
  'moderation.notice': true,
  'moderation.appeal_resolved': true,
};

const TARGETS: Record<NotificationTargetKind, true> = {
  none: true,
  for_you: true,
  connection: true,
  conversation: true,
  cupid_activity: true,
  reputation: true,
  badges: true,
  ranking: true,
  rewards: true,
  reward: true,
  account_sessions: true,
  account_security: true,
  safety_measures: true,
};

export interface PushData {
  /** Id de la notificación del centro (si la hay) para marcarla leída. */
  nid: string | null;
  kind: NotificationKind;
  target: NotificationTarget;
}

/** `data` de un push (`{v: 1, nid, kind, target, ref}`); `null` si algo no es válido. */
export function parsePushData(data: unknown): PushData | null {
  if (!data || typeof data !== 'object') return null;
  const d = data as Record<string, unknown>;
  if (d.v !== 1) return null;
  if (typeof d.kind !== 'string' || !Object.prototype.hasOwnProperty.call(KINDS, d.kind)) {
    return null;
  }
  if (typeof d.target !== 'string' || !Object.prototype.hasOwnProperty.call(TARGETS, d.target)) {
    return null;
  }
  if (d.ref !== undefined && d.ref !== null && typeof d.ref !== 'string') return null;
  return {
    nid: typeof d.nid === 'string' && UUID.test(d.nid) ? d.nid : null,
    kind: d.kind as NotificationKind,
    target: { kind: d.target as NotificationTargetKind, ref: (d.ref as string | null) ?? null },
  };
}

// --- textos ---------------------------------------------------------------------------------------

export const ICON_OF: Record<NotificationIcon, string> = {
  recommendation: 'sparkles',
  connection: 'link',
  message: 'chatbubble-ellipses',
  cupid: 'people',
  level: 'trending-up',
  badge: 'ribbon',
  ranking: 'stats-chart-outline',
  reward: 'diamond',
  security: 'shield-checkmark',
  notice: 'information-circle-outline',
} as const;

export const CATEGORY_TEXT: Record<NotificationCategory, { title: string; description: string }> = {
  recommendations: {
    title: 'Recomendaciones',
    description: 'Cuando tengas recomendaciones nuevas en «Para ti».',
  },
  matches: { title: 'Conexiones', description: 'Cuando conectes con alguien.' },
  messages: { title: 'Mensajes', description: 'Mensajes nuevos de tus conexiones.' },
  cupid: {
    title: 'Actividad como Cupido',
    description: 'Cuando una recomendación tuya acabe en conexión.',
  },
  achievements: { title: 'Logros', description: 'Niveles, insignias y ranking.' },
  rewards: {
    title: 'Recompensas',
    description: 'Recompensas que desbloqueas, que van a caducar o se retiran.',
  },
  account: {
    title: 'Seguridad y cuenta',
    description: 'Inicios de sesión, cambios de contraseña y avisos de moderación.',
  },
};

export const PUSH_MODE_TEXT: Record<PushMode, { title: string; description: string }> = {
  generic: {
    title: 'Genérico (recomendado)',
    description: 'Avisos sin datos de nadie, como «Tienes un mensaje nuevo».',
  },
  detailed: {
    title: 'Detallado',
    description:
      'Incluye el nombre de pila en mensajes y conexiones. Nunca el texto de los mensajes.',
  },
  off: {
    title: 'Sin notificaciones push',
    description: 'No se envían avisos al teléfono; todo sigue en el centro de notificaciones.',
  },
};

export const EMPTY_CENTER_MESSAGE =
  'Aquí verás lo importante: nuevas conexiones, recomendaciones y avisos de tu cuenta';

/** «99+» cuando hay tope o más de 99. */
export function badgeLabel(count: number, capped: boolean): string {
  return capped || count > 99 ? '99+' : String(count);
}

export function bellLabel(count: number, capped: boolean): string {
  if (count <= 0 && !capped) return 'Notificaciones';
  return capped || count > 99
    ? 'Notificaciones, más de 99 sin leer'
    : `Notificaciones, ${count} sin leer`;
}

const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

const dayNumber = (d: Date) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86_400_000;

/** «ahora», «hace 5 min», «hace 3 h», «ayer», «12 dic» (con año si no es el actual). */
export function relativeTime(iso: string, now: Date = new Date()): string {
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return '';
  const minutes = Math.floor((now.getTime() - then.getTime()) / 60_000);
  if (minutes < 1) return 'ahora';
  if (minutes < 60) return `hace ${minutes} min`;
  const days = dayNumber(now) - dayNumber(then);
  if (days <= 0) return `hace ${Math.floor(minutes / 60)} h`;
  if (days === 1) return 'ayer';
  const base = `${then.getDate()} ${MONTHS[then.getMonth()]}`;
  return then.getFullYear() === now.getFullYear() ? base : `${base} ${then.getFullYear()}`;
}

/** Opciones de hora cada 30 minutos («00:00» … «23:30»). */
export const HALF_HOURS: readonly string[] = Array.from({ length: 48 }, (_, i) => {
  const hours = String(Math.floor(i / 2)).padStart(2, '0');
  return `${hours}:${i % 2 === 0 ? '00' : '30'}`;
});
