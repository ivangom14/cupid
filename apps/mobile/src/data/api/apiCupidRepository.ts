// Repositorio de asignaciones de Cupido contra la API (Fase 5, cuentas). El servidor decide qué
// parejas ve cada Cupido; aquí solo se piden, se confirman y se mapean a dominio. Nunca recurre al
// mock. Tras `dispose` ninguna petición sale ni resuelve (cierre de sesión / cambio de cuenta).
import type {
  AssignmentRequest,
  CupidActivity as ApiCupidActivity,
  CupidAssignment,
  CupidAssignmentBatch,
  EvaluationHistoryPage as ApiHistoryPage,
  EvaluationReceipt as ApiReceipt,
  EvaluationRequest,
  PairQuip,
} from '@/contracts/api.generated';
import { ScopeDisposedError } from '@/domain/profile';
import type {
  AssignedPair,
  AssignmentBatch,
  CupidActivity,
  EvaluationHistoryPage,
  EvaluationReceipt,
} from '@/domain/assignments';

import type { CupidAssignmentsRepository } from '../repositories';
import { translateAssignmentError, translateEvaluationError } from './errors';
import { toAssignedPair } from './mappers';
import type { ApiTransport } from './transport';

const BASE = '/cupid/assignments';
const EVALUATIONS = '/cupid/evaluations';

const toReceipt = (r: ApiReceipt): EvaluationReceipt => ({
  assignmentId: r.assignmentId,
  decision: r.decision,
  operationId: r.operationId,
  recordedAt: r.recordedAt,
  replayed: r.replayed,
  activity: { ...r.activity },
});
const toActivity = (a: ApiCupidActivity): CupidActivity => ({
  totals: { ...a.totals },
  today: { ...a.today },
  last7Days: { ...a.last7Days },
  last30Days: { ...a.last30Days },
  recentDays: a.recentDays.map((d) => ({ ...d })),
  lastEvaluatedAt: a.lastEvaluatedAt,
  dailyLimit: a.dailyLimit,
  remainingToday: a.remainingToday,
});

export interface ApiCupidRepository extends CupidAssignmentsRepository {
  dispose(): void;
}

export function createApiCupidRepository(transport: ApiTransport): ApiCupidRepository {
  const controller = new AbortController();
  const live = () => {
    if (controller.signal.aborted) throw new ScopeDisposedError();
  };
  const url = (path: string) => transport.absoluteUrl(path);

  const guard = async <T>(
    work: () => Promise<T>,
    translate: (e: unknown) => unknown = translateAssignmentError,
  ): Promise<T> => {
    live();
    let result: T;
    try {
      result = await work();
    } catch (error) {
      if (controller.signal.aborted) throw new ScopeDisposedError();
      throw translate(error);
    }
    if (controller.signal.aborted) throw new ScopeDisposedError();
    return result;
  };

  const toBatch = (b: CupidAssignmentBatch): AssignmentBatch => ({
    items: b.items.map((a) => toAssignedPair(a, url)),
    maxOpen: b.maxOpen,
    exhausted: b.exhausted,
  });
  // Los ids viajan en la ruta: se codifican por si el servidor cambia su formato.
  const one = (id: string) => `${BASE}/${encodeURIComponent(id)}`;

  return {
    listAssignments: () =>
      guard(async () =>
        toBatch(await transport.request<CupidAssignmentBatch>({ method: 'GET', path: BASE })),
      ),
    requestAssignments: (want) =>
      guard(async () => {
        const body: AssignmentRequest = { want };
        return toBatch(
          await transport.request<CupidAssignmentBatch>({ method: 'POST', path: BASE, body }),
        );
      }),
    getAssignment: (id) =>
      guard(async (): Promise<AssignedPair> =>
        toAssignedPair(
          await transport.request<CupidAssignment>({ method: 'GET', path: one(id) }),
          url,
        ),
      ),
    getQuip: (id) =>
      guard(async (): Promise<PairQuip> => {
        const q = await transport.request<PairQuip>({ method: 'GET', path: `${one(id)}/quip` });
        return { text: q.text, source: q.source, retryAfterSeconds: q.retryAfterSeconds };
      }),
    confirmView: (id) =>
      guard(async (): Promise<AssignedPair> =>
        toAssignedPair(
          await transport.request<CupidAssignment>({ method: 'POST', path: `${one(id)}/view` }),
          url,
        ),
      ),
    evaluate: (id, decision, operationId) =>
      guard(async () => {
        const body: EvaluationRequest = { decision, operationId };
        return toReceipt(
          await transport.request<ApiReceipt>({
            method: 'POST',
            path: `${one(id)}/evaluation`,
            body,
          }),
        );
      }, translateEvaluationError),
    getOperation: (operationId) =>
      guard(
        async () =>
          toReceipt(
            await transport.request<ApiReceipt>({
              method: 'GET',
              path: `${EVALUATIONS}/operations/${encodeURIComponent(operationId)}`,
            }),
          ),
        translateEvaluationError,
      ),
    getActivity: () =>
      guard(
        async () =>
          toActivity(
            await transport.request<ApiCupidActivity>({ method: 'GET', path: '/cupid/activity' }),
          ),
        translateEvaluationError,
      ),
    listHistory: (cursor) =>
      guard(async (): Promise<EvaluationHistoryPage> => {
        const query = new URLSearchParams();
        if (cursor) query.set('cursor', cursor);
        const qs = query.toString();
        const page = await transport.request<ApiHistoryPage>({
          method: 'GET',
          path: qs ? `${EVALUATIONS}?${qs}` : EVALUATIONS,
        });
        return {
          items: page.items.map((i) => ({ ...i })),
          nextCursor: page.nextCursor,
        };
      }, translateEvaluationError),
    dispose: () => controller.abort(),
  };
}
