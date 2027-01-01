// Fase 8: seguridad, bloqueos, denuncias y medidas. Tipos de la API desde `contracts` (no se
// duplican); aquí solo el error tipado, los textos en español y utilidades puras de la interfaz.
import type {
  ActionKind,
  AppealSummary,
  Capability,
  CategoryOut,
  ReportCategory,
  ReportTargetIn,
  TargetKind,
} from '@/contracts/api.generated';

export type { Capability, ReportCategory, TargetKind };

/** Códigos que la interfaz distingue en las rutas de seguridad, denuncias y medidas. */
export type SafetyFailureCode =
  | 'target_not_found'
  | 'block_not_found'
  | 'cannot_block_self'
  | 'account_suspended'
  | 'capability_restricted'
  | 'rate_limited'
  | 'invalid_report_category'
  | 'invalid_request'
  | 'appeal_exists'
  | 'measure_not_found'
  | 'measure_not_applicable';

/** Error tipado: nunca lleva el texto del servidor (`detail`). */
export class SafetyError extends Error {
  readonly code: SafetyFailureCode;
  readonly retryAfterSeconds: number | null;
  constructor(code: SafetyFailureCode, retryAfterSeconds: number | null = null) {
    super(`safety:${code}`);
    this.name = 'SafetyError';
    this.code = code;
    this.retryAfterSeconds = retryAfterSeconds;
    Object.setPrototypeOf(this, SafetyError.prototype);
  }
}

/** Referencia que la persona legítimamente tiene (nunca un id de cuenta ajeno). */
export type SafetyTargetRef = ReportTargetIn;

/** Objetivo de una acción de seguridad: referencia + nombre de pila para los textos. */
export interface SafetyTarget {
  ref: SafetyTargetRef;
  /** Solo nombre de pila (nunca apellidos). */
  name: string;
  /** Referencia con la que se BLOQUEA si no es la propia (un mensaje se bloquea por su conversación). */
  blockAs?: SafetyTargetRef;
}

export const pairMemberTarget = (
  assignmentId: string,
  side: 'a' | 'b',
  name: string,
): SafetyTarget => ({ ref: { kind: 'assignment_member', id: assignmentId, side }, name });

export const recommendationTarget = (id: string, name: string): SafetyTarget => ({
  ref: { kind: 'recommendation', id },
  name,
});

export const matchTarget = (id: string, name: string): SafetyTarget => ({
  ref: { kind: 'match', id },
  name,
});

/** Conversación del chat (Fase 9): el id es el del match; el servidor termina el match al bloquear. */
export const conversationTarget = (id: string, name: string): SafetyTarget => ({
  ref: { kind: 'conversation', id },
  name,
});

/** Un mensaje RECIBIDO (solo ese mensaje, nunca el historial); bloquear a su autor va por la conversación. */
export const messageTarget = (id: string, conversationId: string, name: string): SafetyTarget => ({
  ref: { kind: 'message', id },
  name,
  blockAs: { kind: 'conversation', id: conversationId },
});

/** Foto concreta de una persona (por la vía por la que se ve) y su posición 0..5. */
export const photoTarget = (
  via: TargetKind,
  id: string,
  position: number,
  name: string,
  side?: 'a' | 'b',
): SafetyTarget => ({
  ref: { kind: 'photo', id, via, position, ...(side ? { side } : {}) },
  name,
});

/** Motivos de denuncia: ids estables de la API → etiqueta en español. */
export const REPORT_CATEGORY_LABELS: Record<ReportCategory, string> = {
  fake_profile: 'Perfil falso o suplantación',
  underage: 'Parece menor de edad',
  harassment: 'Acoso o insistencia',
  threats: 'Amenazas',
  hate: 'Odio o discriminación',
  inappropriate_photos: 'Fotos inapropiadas',
  sexual_content: 'Contenido sexual',
  unauthorized_photos: 'Fotos de otra persona o sin permiso',
  scam: 'Estafa o petición de dinero',
  spam: 'Spam o publicidad',
  abusive_behaviour: 'Comportamiento abusivo',
  safety_risk: 'Riesgo para la seguridad',
  impersonation: 'Suplantación de identidad',
  extortion: 'Extorsión o chantaje',
  non_consensual_intimate: 'Contenido sexual sin consentimiento',
  child_sexual_exploitation: 'Explotación sexual de menores',
  other: 'Otro motivo',
};

export const reportCategoryLabel = (id: string): string =>
  (REPORT_CATEGORY_LABELS as Record<string, string>)[id] ?? 'Otro motivo';

/** Categorías permitidas para el tipo de objetivo (las que el servidor lista para él). */
export function categoriesForTarget(
  categories: readonly CategoryOut[],
  kind: TargetKind,
): ReportCategory[] {
  return categories.filter((c) => c.targets.includes(kind)).map((c) => c.id);
}

export const REPORT_DESCRIPTION_MAX = 1000;
export const APPEAL_STATEMENT_MAX = 1000;

export const REPORT_STATUS_LABELS = {
  received: 'Recibida',
  in_review: 'En revisión',
  closed: 'Cerrada',
} as const;

export const MEASURE_KIND_LABELS: Record<ActionKind, string> = {
  no_violation: 'Sin incumplimiento',
  warning: 'Aviso',
  correction_request: 'Petición de corrección',
  content_removal: 'Contenido retirado',
  restrict_publish: 'Publicación limitada',
  restrict_evaluate: 'Valoración limitada',
  restrict_discover: 'Aparición limitada',
  restrict_contact: 'Contacto limitado',
  suspension_temporary: 'Suspensión temporal',
  suspension_indefinite: 'Suspensión',
  permanent_disable: 'Cuenta deshabilitada',
};

export const MEASURE_STATUS_LABELS = {
  active: 'Activa',
  completed: 'Cumplida',
  expired: 'Caducada',
  revoked: 'Retirada',
} as const;

export const APPEAL_STATUS_LABELS: Record<AppealSummary['status'], string> = {
  pending: 'Recibida',
  in_review: 'En revisión',
  upheld: 'Estimada',
  rejected: 'Desestimada',
  closed: 'Cerrada',
};

/** Texto del resultado de una apelación (sin detalles de quién la revisó). */
export function appealOutcomeText(appeal: AppealSummary): string {
  if (appeal.status === 'upheld') return 'Hemos revisado tu apelación y la medida se ha retirado.';
  if (appeal.status === 'rejected') return 'Hemos revisado tu apelación y la medida se mantiene.';
  if (appeal.status === 'closed') return 'La apelación se ha cerrado.';
  return 'Hemos recibido tu apelación. Una persona la revisará.';
}

/** Nombre del campo del perfil retirado → etiqueta en español. */
export const FIELD_LABELS: Record<string, string> = {
  bio: 'Descripción',
  occupation: 'Ocupación',
  first_name: 'Nombre',
};

export const fieldLabel = (field: string): string => FIELD_LABELS[field] ?? 'Un texto de tu perfil';

export const CAPABILITY_RESTRICTED_NOTICE =
  'Esta función no está disponible ahora mismo en tu cuenta.';
export const SUSPENDED_TITLE = 'Tu cuenta está suspendida';
