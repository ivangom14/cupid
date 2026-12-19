// Envío de decisiones y reversiones de «Para ti» y de «Finalizar conexión» (Fase 7). Vive en
// MEMORIA y por repositorio (= ámbito de cuenta): al cambiar de cuenta o cerrar sesión el
// repositorio se desecha y con él esta cola; nada se persiste (sin decisiones offline).
//  - Un `operationId` por acción, generado una vez y repetido en todo reintento (idempotencia).
//  - Solo red/5xx se reintenta solo (0,5 / 1,5 / 4 s). Antes de cada reintento se consulta
//    `/connections/operations/{id}`: si el servidor ya la registró (respuesta perdida) se usa su recibo.
//  - Una segunda pulsación de la misma acción comparte la petición en vuelo (sin duplicar).
//  - Tras un fallo de red definitivo se conserva el `operationId`: repetir la acción es seguro.
import type { ConnectionsRepository } from '@/data/repositories';
import {
  ConnectionsError,
  type ConnectionReceipt,
  type DecisionKind,
  type RevertKind,
} from '@/domain/connections';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { newUuid } from '@/lib/uuid';

/** Esperas antes de cada reintento automático (solo red/5xx), con el mismo `operationId`. */
export const DECISION_RETRY_DELAYS_MS = [500, 1500, 4000] as const;

let delaysOverride: readonly number[] | null = null;
/** Solo pruebas: esperas más cortas en los ejecutores que se creen después. */
export function setDecisionRetryDelaysForTests(delays: readonly number[] | null) {
  delaysOverride = delays;
}

interface Options {
  delays?: readonly number[];
  sleep?: (ms: number) => Promise<void>;
}

const defaultSleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

export class DecisionRunner {
  private inflight = new Map<string, Promise<ConnectionReceipt>>();
  private operationIds = new Map<string, string>();
  private disposed = false;
  private sleep: (ms: number) => Promise<void>;
  private delays: readonly number[];

  constructor(
    private repo: ConnectionsRepository,
    options: Options = {},
  ) {
    this.sleep = options.sleep ?? defaultSleep;
    this.delays = options.delays ?? DECISION_RETRY_DELAYS_MS;
  }

  decide(recommendationId: string, decision: DecisionKind): Promise<ConnectionReceipt> {
    return this.run(`decide:${recommendationId}:${decision}`, (op) =>
      this.repo.decide(recommendationId, decision, op),
    );
  }

  revert(recommendationId: string, kind: RevertKind): Promise<ConnectionReceipt> {
    return this.run(`${kind}:${recommendationId}`, (op) =>
      this.repo.revert(recommendationId, kind, op),
    );
  }

  end(connectionId: string): Promise<ConnectionReceipt> {
    return this.run(`end:${connectionId}`, (op) => this.repo.endConnection(connectionId, op));
  }

  /** Descarta todo (cierre de sesión / cambio de cuenta): nada sale ya de este ejecutor. */
  dispose() {
    this.disposed = true;
    this.inflight.clear();
    this.operationIds.clear();
  }

  private run(
    key: string,
    send: (operationId: string) => Promise<ConnectionReceipt>,
  ): Promise<ConnectionReceipt> {
    if (this.disposed) return Promise.reject(new ScopeDisposedError());
    const existing = this.inflight.get(key);
    if (existing) return existing;
    let operationId = this.operationIds.get(key);
    if (!operationId) {
      operationId = newUuid();
      this.operationIds.set(key, operationId);
    }
    const promise = this.attempt(key, operationId, send).finally(() => {
      if (this.inflight.get(key) === promise) this.inflight.delete(key);
    });
    this.inflight.set(key, promise);
    return promise;
  }

  private async attempt(
    key: string,
    operationId: string,
    send: (operationId: string) => Promise<ConnectionReceipt>,
  ): Promise<ConnectionReceipt> {
    for (let attempt = 0; ; attempt += 1) {
      try {
        const receipt = await send(operationId);
        this.operationIds.delete(key);
        return receipt;
      } catch (error) {
        if (error instanceof ScopeDisposedError || this.disposed) throw error;
        if (!(error instanceof ConnectionError)) {
          // Rechazo definitivo del servidor: la acción no se repite con el mismo id (salvo límite
          // de ritmo, que no consumió la operación).
          if (!(error instanceof ConnectionsError && error.code === 'rate_limited')) {
            this.operationIds.delete(key);
          }
          throw error;
        }
        if (attempt >= this.delays.length) throw error;
        await this.sleep(this.delays[attempt]!);
        if (this.disposed) throw new ScopeDisposedError();
        // ¿Se perdió solo la respuesta? Si el servidor ya la registró, ese recibo es el resultado.
        try {
          const known = await this.repo.getOperation(operationId);
          this.operationIds.delete(key);
          return known;
        } catch (lookup) {
          if (lookup instanceof ScopeDisposedError || this.disposed) throw lookup;
          // `operation_not_found` o fallo de red: se reenvía con el mismo `operationId`.
        }
      }
    }
  }
}

const registry = new WeakMap<object, DecisionRunner>();

/** Ejecutor del repositorio de la cuenta actual (se crea la primera vez). */
export function getDecisionRunner(repo: ConnectionsRepository): DecisionRunner {
  let runner = registry.get(repo);
  if (!runner) {
    runner = new DecisionRunner(repo, { delays: delaysOverride ?? undefined });
    registry.set(repo, runner);
  }
  return runner;
}
