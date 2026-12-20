// Repositorio de seguridad contra la API (Fase 8, cuentas): bloqueos, centro de seguridad, denuncias
// y medidas propias. El servidor decide todo; aquí solo se pide y se traduce el error. Nunca recurre
// al mock. Tras `dispose` ninguna petición sale ni resuelve (cierre de sesión / cambio de cuenta).
import type {
  AppealIn,
  AppealOut,
  BlockOut,
  BlockPage,
  BlockRequest,
  CategoryOut,
  MeasuresOut,
  ReportIn,
  ReportPage,
  ReportReceiptOut,
  SafetyCenter,
  SafetyStatus,
} from '@/contracts/api.generated';
import { ScopeDisposedError } from '@/domain/profile';

import type { SafetyRepository } from '../repositories';
import { translateSafetyError } from './errors';
import type { ApiTransport } from './transport';

const enc = encodeURIComponent;
const page = (cursor?: string | null) => (cursor ? `?cursor=${enc(cursor)}` : '');

export interface ApiSafetyRepository extends SafetyRepository {
  dispose(): void;
}

export function createApiSafetyRepository(transport: ApiTransport): ApiSafetyRepository {
  const controller = new AbortController();
  const live = () => {
    if (controller.signal.aborted) throw new ScopeDisposedError();
  };
  const guard = async <T>(work: () => Promise<T>): Promise<T> => {
    live();
    let result: T;
    try {
      result = await work();
    } catch (error) {
      if (controller.signal.aborted) throw new ScopeDisposedError();
      throw translateSafetyError(error);
    }
    if (controller.signal.aborted) throw new ScopeDisposedError();
    return result;
  };
  const get = <T>(path: string) => guard(() => transport.request<T>({ method: 'GET', path }));

  return {
    source: 'api',
    getStatus: () => get<SafetyStatus>('/safety/status'),
    getCenter: () => get<SafetyCenter>('/safety/center'),
    listBlocks: (cursor) => get<BlockPage>(`/safety/blocks${page(cursor)}`),
    block: (target, operationId) =>
      guard(() => {
        const body: BlockRequest = { target, operationId };
        return transport.request<BlockOut>({ method: 'POST', path: '/safety/blocks', body });
      }),
    unblock: (blockId) =>
      guard(async () => {
        await transport.request<unknown>({
          method: 'DELETE',
          path: `/safety/blocks/${enc(blockId)}`,
        });
      }),
    getCategories: () => get<CategoryOut[]>('/reports/categories'),
    report: ({ target, category, description, operationId }) =>
      guard(() => {
        const body: ReportIn = {
          target,
          category,
          operationId,
          ...(description ? { description } : {}),
        };
        return transport.request<ReportReceiptOut>({ method: 'POST', path: '/reports', body });
      }),
    listReports: (cursor) => get<ReportPage>(`/reports${page(cursor)}`),
    getMeasures: () => get<MeasuresOut>('/me/measures'),
    appeal: (measureId, statement, operationId) =>
      guard(() => {
        const body: AppealIn = { operationId, ...(statement ? { statement } : {}) };
        return transport.request<AppealOut>({
          method: 'POST',
          path: `/me/measures/${enc(measureId)}/appeal`,
          body,
        });
      }),
    dispose: () => controller.abort(),
  };
}
