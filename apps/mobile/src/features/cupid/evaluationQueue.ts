// Cola de envío de evaluaciones de Cupido (Fase 6). Vive en MEMORIA y por repositorio (= ámbito de
// cuenta): al cambiar de cuenta o cerrar sesión el repositorio se desecha y con él esta cola; sus
// operaciones ya no pueden emitir ninguna petición (`ScopeDisposedError`). Nada se persiste: no hay
// votación offline.
//
// Estados de cada operación: pending → sending → confirmed | rejected | failed.
//  - El `operationId` se genera UNA vez por tarjeta y se repite en todo reintento (idempotencia).
//  - Solo red/5xx se reintenta solos (3 reintentos: 0,5 / 1,5 / 4 s). Lo demás no se reintenta.
//  - 401 lo resuelve el transporte (renovación de la Fase 3); aquí no se toca.
import type { QueryClient } from '@tanstack/react-query';

import type { CupidAssignmentsRepository } from '@/data/repositories';
import {
  AssignmentError,
  type CupidActivity,
  type EvaluationDecision,
  type EvaluationReceipt,
} from '@/domain/assignments';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { newUuid } from '@/lib/uuid';

export const ACTIVITY_KEY = ['cupid', 'activity'] as const;
/** Esperas antes de cada reintento automático (solo red/5xx), con el mismo `operationId`. */
export const RETRY_DELAYS_MS = [500, 1500, 4000] as const;
/** Operaciones ya resueltas que se recuerdan (para no repintar tarjetas ya evaluadas). */
const KEEP_RESOLVED = 50;

export type EvaluationOpStatus = 'pending' | 'sending' | 'confirmed' | 'rejected' | 'failed';
export type EvaluationFailure =
  | 'already_recorded'
  | 'unavailable'
  | 'daily_limit'
  | 'rate_limited'
  | 'no_role'
  | 'restricted'
  | 'network'
  | 'unknown';

export interface EvaluationOp {
  assignmentId: string;
  decision: EvaluationDecision;
  operationId: string;
  status: EvaluationOpStatus;
  /** Motivo de `rejected` / `failed`. */
  reason: EvaluationFailure | null;
  retryAfterSeconds: number | null;
  receipt: EvaluationReceipt | null;
}

export type SubmitResult = 'accepted' | 'duplicate' | 'full';

let delaysOverride: readonly number[] | null = null;
/** Solo pruebas: esperas más cortas en los reintentos de las colas que se creen después. */
export function setRetryDelaysForTests(delays: readonly number[] | null) {
  delaysOverride = delays;
}

interface Options {
  /** Esperas antes de cada reintento (por defecto `RETRY_DELAYS_MS`). */
  delays?: readonly number[];
  /** Máximo de operaciones sin resolver (pending, sending o failed). */
  maxOpen: number;
  client: QueryClient;
  sleep?: (ms: number) => Promise<void>;
}

const defaultSleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

function classify(error: unknown): { status: 'rejected' | 'failed'; reason: EvaluationFailure } {
  if (error instanceof AssignmentError) {
    switch (error.code) {
      case 'evaluation_conflict':
      case 'operation_id_reused':
        return { status: 'rejected', reason: 'already_recorded' };
      case 'assignment_expired':
      case 'assignment_unavailable':
      case 'assignment_not_found':
        return { status: 'rejected', reason: 'unavailable' };
      case 'daily_limit_reached':
        return { status: 'rejected', reason: 'daily_limit' };
      case 'cupid_role_required':
        return { status: 'rejected', reason: 'no_role' };
      case 'capability_restricted':
        return { status: 'rejected', reason: 'restricted' };
      case 'rate_limited':
        return { status: 'failed', reason: 'rate_limited' };
      default:
        return { status: 'failed', reason: 'unknown' };
    }
  }
  return { status: 'failed', reason: error instanceof ConnectionError ? 'network' : 'unknown' };
}

/** Operaciones que la persona puede volver a lanzar: fallo definitivo o rechazo que no consumió la tarjeta. */
const isReusable = (op: EvaluationOp) =>
  op.status === 'failed' ||
  (op.status === 'rejected' &&
    (op.reason === 'daily_limit' || op.reason === 'no_role' || op.reason === 'restricted'));

export class EvaluationQueue {
  private ops = new Map<string, EvaluationOp>();
  private listeners = new Set<() => void>();
  private snapshotCache: readonly EvaluationOp[] = [];
  private running = new Set<string>();
  private disposed = false;
  private client: QueryClient;
  maxOpen: number;
  private sleep: (ms: number) => Promise<void>;
  private delays: readonly number[];

  constructor(
    private repo: CupidAssignmentsRepository,
    options: Options,
  ) {
    this.maxOpen = options.maxOpen;
    this.client = options.client;
    this.sleep = options.sleep ?? defaultSleep;
    this.delays = options.delays ?? RETRY_DELAYS_MS;
  }

  /** El cliente de consultas puede cambiar entre montajes (pruebas); siempre se usa el último. */
  attach(client: QueryClient, maxOpen: number) {
    this.client = client;
    this.maxOpen = maxOpen;
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => void this.listeners.delete(listener);
  };
  getSnapshot = (): readonly EvaluationOp[] => this.snapshotCache;

  private emit() {
    this.snapshotCache = [...this.ops.values()];
    for (const l of this.listeners) l();
  }
  private patch(id: string, change: Partial<EvaluationOp>) {
    const op = this.ops.get(id);
    if (!op || this.disposed) return;
    this.ops.set(id, { ...op, ...change });
    this.emit();
  }
  private unresolved() {
    let n = 0;
    for (const op of this.ops.values()) {
      if (op.status === 'pending' || op.status === 'sending' || op.status === 'failed') n += 1;
    }
    return n;
  }
  private prune() {
    const resolved = [...this.ops.entries()].filter(
      ([, o]) => o.status === 'confirmed' || o.status === 'rejected',
    );
    for (const [id] of resolved.slice(0, Math.max(0, resolved.length - KEEP_RESOLVED))) {
      this.ops.delete(id);
    }
  }

  /**
   * Encola la decisión de una tarjeta. Una sola operación por tarjeta: una segunda pulsación (o
   * gesto + botón) devuelve `duplicate`. Si la anterior falló del todo y la persona decide igual,
   * se reutiliza su `operationId`; si decide otra cosa, es una operación nueva.
   */
  submit(assignmentId: string, decision: EvaluationDecision): SubmitResult {
    if (this.disposed) return 'full';
    const existing = this.ops.get(assignmentId);
    if (existing && !isReusable(existing)) return 'duplicate';
    // Una operación fallida ya ocupa su plaza; las demás necesitan una libre.
    if ((!existing || existing.status === 'rejected') && this.unresolved() >= this.maxOpen) {
      return 'full';
    }
    const reuse = existing?.status === 'failed' && existing.decision === decision;
    const op: EvaluationOp = {
      assignmentId,
      decision,
      operationId: reuse ? existing.operationId : newUuid(),
      status: 'pending',
      reason: null,
      retryAfterSeconds: null,
      receipt: null,
    };
    this.ops.set(assignmentId, op);
    this.prune();
    this.emit();
    void this.run(assignmentId);
    return 'accepted';
  }

  /** «Reintentar» tras un fallo definitivo: mismo `operationId`, misma decisión. */
  retry(assignmentId: string): boolean {
    const op = this.ops.get(assignmentId);
    if (!op || this.disposed || !isReusable(op)) return false;
    this.patch(assignmentId, { status: 'pending', reason: null, retryAfterSeconds: null });
    void this.run(assignmentId);
    return true;
  }

  /** Descarta todo (cierre de sesión / cambio de cuenta): nada sale ya de esta cola. */
  dispose() {
    this.disposed = true;
    this.ops.clear();
    this.listeners.clear();
    this.snapshotCache = [];
  }

  private async run(id: string) {
    if (this.running.has(id)) return;
    this.running.add(id);
    try {
      for (let attempt = 0; ; attempt += 1) {
        const op = this.ops.get(id);
        if (!op || this.disposed) return;
        this.patch(id, { status: 'sending' });
        try {
          const receipt = await this.repo.evaluate(id, op.decision, op.operationId);
          if (this.disposed) return;
          this.confirmed(id, receipt);
          return;
        } catch (error) {
          if (error instanceof ScopeDisposedError || this.disposed) return;
          const retryable = error instanceof ConnectionError;
          if (retryable && attempt < this.delays.length) {
            this.patch(id, { status: 'pending' });
            await this.sleep(this.delays[attempt]!);
            continue;
          }
          const { status, reason } = classify(error);
          this.patch(id, {
            status,
            reason,
            retryAfterSeconds: error instanceof AssignmentError ? error.retryAfterSeconds : null,
          });
          if (reason === 'already_recorded') void this.refreshActivity();
          return;
        }
      }
    } finally {
      this.running.delete(id);
    }
  }

  private confirmed(id: string, receipt: EvaluationReceipt) {
    this.patch(id, { status: 'confirmed', reason: null, receipt });
    // Los contadores solo cambian con la confirmación del servidor (nunca de forma optimista).
    this.client.setQueryData<CupidActivity>(ACTIVITY_KEY, (old) =>
      old ? { ...old, totals: { ...receipt.activity } } : old,
    );
    void this.refreshActivity();
  }

  private async refreshActivity() {
    try {
      await this.client.invalidateQueries({ queryKey: ACTIVITY_KEY });
    } catch {
      // La actividad se recarga al abrir el perfil.
    }
  }
}

const registry = new WeakMap<object, EvaluationQueue>();

/** Cola del repositorio de la cuenta actual (se crea la primera vez). */
export function getEvaluationQueue(
  repo: CupidAssignmentsRepository,
  client: QueryClient,
  maxOpen: number,
): EvaluationQueue {
  let queue = registry.get(repo);
  if (!queue) {
    queue = new EvaluationQueue(repo, { client, maxOpen, delays: delaysOverride ?? undefined });
    registry.set(repo, queue);
  } else {
    queue.attach(client, maxOpen);
  }
  return queue;
}
