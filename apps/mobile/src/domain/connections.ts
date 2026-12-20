// Fase 7: recomendaciones reales, decisiones, conexiones e impacto. Tipos de dominio de la app
// (no los de la API): solo lo que la interfaz necesita; nunca ids de cuenta, géneros ni distancias.
import type { AffinitySpark, PublicProfile, Recommendation } from './types';

/** Códigos de error de la Fase 7 que la interfaz distingue (`ConnectionErrorCode` de la API). */
export type ConnectionFailureCode =
  | 'recommendation_not_found'
  | 'recommendation_expired'
  | 'recommendation_unavailable'
  | 'decision_conflict'
  | 'undo_not_allowed'
  | 'already_matched'
  | 'operation_id_reused'
  | 'operation_not_found'
  | 'match_not_found'
  | 'seeking_required'
  | 'cupid_role_required'
  | 'rate_limited';

/** Error tipado de las conexiones: nunca lleva el texto del servidor (`detail`). */
export class ConnectionsError extends Error {
  readonly code: ConnectionFailureCode;
  readonly retryAfterSeconds: number | null;
  /** Solo con `already_matched`: el match que ya existe. */
  readonly matchId: string | null;
  constructor(
    code: ConnectionFailureCode,
    retryAfterSeconds: number | null = null,
    matchId: string | null = null,
  ) {
    super(`connections:${code}`);
    this.name = 'ConnectionsError';
    this.code = code;
    this.retryAfterSeconds = retryAfterSeconds;
    this.matchId = matchId;
    Object.setPrototypeOf(this, ConnectionsError.prototype);
  }
}

/** Por qué la persona recibe (o no) recomendaciones: estados naturales de «Para ti». */
export type RecommendationEligibility =
  'ready' | 'not_seeking' | 'consent_required' | 'profile_incomplete' | 'restricted';

/** Feed real: nuevas (`pending`) y revisadas juntas; la pantalla las separa por `status`. */
export interface RecommendationList {
  items: Recommendation[];
  eligibility: RecommendationEligibility;
  hasMore: boolean;
  /** Matches aún sin celebrar (solo orienta; la lista de `/matches` manda). */
  pendingCelebrations: number;
}

export type DecisionKind = 'interested' | 'declined';
export type RevertKind = 'undo' | 'withdraw' | 'recover';
export type ConnectionOperationKind = 'decide' | RevertKind | 'end_match';
export type ConnectionState = 'pending' | 'interested' | 'declined';
/** `restricted` (Fase 8): la propia cuenta tiene limitado el contacto; la conexión no se termina. */
export type ConnectionStatus = 'active' | 'ended' | 'restricted' | 'unavailable';

/** Resultado confirmado por el servidor de una operación (el original si `replayed`). */
export interface ConnectionReceipt {
  kind: ConnectionOperationKind;
  operationId: string;
  recommendationId: string | null;
  state: ConnectionState | null;
  /** Solo si el servidor creó el match en esta operación (o ya estaba creado). */
  matchId: string | null;
  matchStatus: ConnectionStatus | null;
  recordedAt: string;
  replayed: boolean;
}

/** Conexión en la lista: solo nombre de pila, edad, ciudad y foto principal. */
export interface ConnectionSummary {
  id: string;
  createdAt: string;
  status: ConnectionStatus;
  /** El servidor aún no ha registrado que esta persona vio la celebración. */
  celebrate: boolean;
  profile: PublicProfile;
}

export interface ConnectionDetail {
  id: string;
  createdAt: string;
  status: ConnectionStatus;
  /** `null` si la conexión ya no está disponible. */
  profile: PublicProfile | null;
  sparks: AffinitySpark[];
  /** El chat llega en la Fase 9: hoy siempre `false`. */
  chatAvailable: boolean;
}

export interface ConnectionPage {
  items: ConnectionSummary[];
  nextCursor: string | null;
}

/** Impacto propio como Cupido: solo cifras agregadas (sin listas, rankings ni porcentajes). */
export interface CupidImpact {
  evaluated: number;
  fits: number;
  supportedPairs: number;
  recommendations: number;
  connections: number;
}
