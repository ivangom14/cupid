import type { CandidatePair } from './types';

/** Códigos de error de `/cupid/*` que la interfaz distingue (contrato de la Fase 5). */
export type AssignmentFailureCode =
  | 'cupid_role_required'
  | 'assignment_not_found'
  | 'assignment_expired'
  | 'assignment_unavailable'
  | 'preview_navigation_disabled'
  | 'rate_limited';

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
  /** El servidor ya registró que la pareja se mostró. */
  viewed: boolean;
}

export interface AssignmentBatch {
  items: AssignedPair[];
  /** Máximo de asignaciones abiertas a la vez (límite de precarga). */
  maxOpen: number;
  /** El servidor no puede ofrecer más parejas ahora. */
  exhausted: boolean;
  /** Navegación de prueba disponible (`preview-skip`); nunca es un voto. */
  previewNavigation: boolean;
}
