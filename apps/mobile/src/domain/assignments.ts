import type { CandidatePair, PairQuip } from './types';

/** Códigos de error de `/cupid/*` que la interfaz distingue (contrato de la Fase 5). */
export type AssignmentFailureCode =
  | 'cupid_role_required'
  | 'assignment_not_found'
  | 'assignment_expired'
  | 'assignment_unavailable'
  | 'rate_limited'
  | 'evaluation_conflict'
  | 'operation_id_reused'
  | 'operation_not_found'
  | 'daily_limit_reached'
  /** Fase 8: la cuenta tiene limitada la valoración (403 `capability_restricted`). */
  | 'capability_restricted';

/** Error tipado de las asignaciones: nunca lleva el texto del servidor (`detail`). */
export class AssignmentError extends Error {
  readonly code: AssignmentFailureCode;
  readonly retryAfterSeconds: number | null;
  constructor(code: AssignmentFailureCode, retryAfterSeconds: number | null = null) {
    super(`assignment:${code}`);
    this.name = 'AssignmentError';
    this.code = code;
    this.retryAfterSeconds = retryAfterSeconds;
    Object.setPrototypeOf(this, AssignmentError.prototype);
  }
}

/** Pareja asignada a esta persona como Cupido (solo cuentas). */
export interface AssignedPair extends CandidatePair {
  assignmentId: string;
  expiresAt: string;
  mediaExpiresAt: string;
  /** Frase divertida incluida con la asignación; `null` si hay que pedirla aparte. */
  quip: PairQuip | null;
  /** El servidor ya registró que la pareja se mostró. */
  viewed: boolean;
}

export interface AssignmentBatch {
  items: AssignedPair[];
  /** Máximo de asignaciones abiertas a la vez (límite de precarga). */
  maxOpen: number;
  /** El servidor no puede ofrecer más parejas ahora. */
  exhausted: boolean;
}

/** Decisión de Cupido: binaria y definitiva (sin deshacer). */
export type EvaluationDecision = 'fit' | 'no_fit';

/** Contadores propios de Cupido, siempre del servidor. */
export interface CupidCounts {
  evaluated: number;
  fits: number;
  noFits: number;
}

export interface CupidActivityDay extends CupidCounts {
  /** Día UTC `AAAA-MM-DD`. */
  day: string;
}

/** Actividad propia como Cupido (solo cuentas): nunca incluye parejas ni perfiles. */
export interface CupidActivity {
  totals: CupidCounts;
  today: CupidCounts;
  last7Days: CupidCounts;
  last30Days: CupidCounts;
  recentDays: CupidActivityDay[];
  lastEvaluatedAt: string | null;
  dailyLimit: number;
  remainingToday: number;
}

/** Resultado confirmado por el servidor de una evaluación (la original si `replayed`). */
export interface EvaluationReceipt {
  assignmentId: string;
  decision: EvaluationDecision;
  operationId: string;
  recordedAt: string;
  replayed: boolean;
  activity: CupidCounts;
}

export interface EvaluationHistoryItem {
  id: string;
  decision: EvaluationDecision;
  evaluatedAt: string;
}

export interface EvaluationHistoryPage {
  items: EvaluationHistoryItem[];
  nextCursor: string | null;
}
