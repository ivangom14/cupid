// Repositorio de recomendaciones reales, decisiones y conexiones contra la API (Fase 7, cuentas).
// El servidor decide todo (qué se recomienda, si hay match, qué se puede deshacer); aquí solo se
// pide, se confirma y se mapea a dominio. Nunca recurre al mock. Tras `dispose` ninguna petición
// sale ni resuelve (cierre de sesión / cambio de cuenta).
import type {
  ConnectionReceipt as ApiReceipt,
  CupidImpact as ApiImpact,
  DecisionRequest,
  MatchDetail,
  MatchPage,
  OperationRequest,
  RecommendationFeed,
  Recommendation as ApiRecommendation,
} from '@/contracts/api.generated';
import type { ConnectionReceipt, CupidImpact, RecommendationList } from '@/domain/connections';
import { ScopeDisposedError } from '@/domain/profile';

import type { ConnectionsRepository } from '../repositories';
import { translateConnectionsError } from './errors';
import { toConnectionDetail, toConnectionSummary, toRecommendation } from './mappers';
import type { ApiTransport } from './transport';

const enc = encodeURIComponent;

const toReceipt = (r: ApiReceipt): ConnectionReceipt => ({
  kind: r.kind,
  operationId: r.operationId,
  recommendationId: r.recommendationId,
  state: r.state,
  matchId: r.matchId,
  matchStatus: r.matchStatus,
  recordedAt: r.recordedAt,
  replayed: r.replayed,
});

const toImpact = (i: ApiImpact): CupidImpact => ({
  evaluated: i.evaluated,
  fits: i.fits,
  supportedPairs: i.supportedPairs,
  recommendations: i.recommendations,
  connections: i.connections,
});

export interface ApiConnectionsRepository extends ConnectionsRepository {
  dispose(): void;
}

export function createApiConnectionsRepository(transport: ApiTransport): ApiConnectionsRepository {
  const controller = new AbortController();
  const live = () => {
    if (controller.signal.aborted) throw new ScopeDisposedError();
  };
  const url = (path: string) => transport.absoluteUrl(path);

  const guard = async <T>(work: () => Promise<T>): Promise<T> => {
    live();
    let result: T;
    try {
      result = await work();
    } catch (error) {
      if (controller.signal.aborted) throw new ScopeDisposedError();
      throw translateConnectionsError(error);
    }
    if (controller.signal.aborted) throw new ScopeDisposedError();
    return result;
  };
  const rec = (id: string) => `/recommendations/${enc(id)}`;
  const post = (path: string, body?: DecisionRequest | OperationRequest) =>
    transport.request<ApiReceipt>({ method: 'POST', path, ...(body ? { body } : {}) });

  return {
    getFeed: (limit) =>
      guard(async (): Promise<RecommendationList> => {
        const feed = await transport.request<RecommendationFeed>({
          method: 'GET',
          path: limit ? `/recommendations?limit=${limit}` : '/recommendations',
        });
        const map = (r: ApiRecommendation) => toRecommendation(r, url);
        return {
          items: [...feed.items.map(map), ...feed.reviewed.map(map)],
          eligibility: feed.eligibility,
          hasMore: feed.hasMore,
          pendingCelebrations: feed.pendingCelebrations,
        };
      }),
    confirmView: (id) =>
      guard(async () => {
        await transport.request<unknown>({ method: 'POST', path: `${rec(id)}/view` });
      }),
    decide: (id, decision, operationId) =>
      guard(async () => toReceipt(await post(`${rec(id)}/decision`, { decision, operationId }))),
    revert: (id, kind, operationId) =>
      guard(async () => toReceipt(await post(`${rec(id)}/${kind}`, { operationId }))),
    getOperation: (operationId) =>
      guard(async () =>
        toReceipt(
          await transport.request<ApiReceipt>({
            method: 'GET',
            path: `/connections/operations/${enc(operationId)}`,
          }),
        ),
      ),
    listConnections: (cursor) =>
      guard(async () => {
        const qs = cursor ? `?cursor=${enc(cursor)}` : '';
        const page = await transport.request<MatchPage>({ method: 'GET', path: `/matches${qs}` });
        return {
          items: page.items.map((m) => toConnectionSummary(m, url)),
          nextCursor: page.nextCursor,
        };
      }),
    getConnection: (id) =>
      guard(async () =>
        toConnectionDetail(
          await transport.request<MatchDetail>({ method: 'GET', path: `/matches/${enc(id)}` }),
          url,
        ),
      ),
    markCelebrated: (id) =>
      guard(async () => {
        await transport.request<unknown>({
          method: 'POST',
          path: `/matches/${enc(id)}/celebrated`,
        });
      }),
    endConnection: (id, operationId) =>
      guard(async () => toReceipt(await post(`/matches/${enc(id)}/end`, { operationId }))),
    getImpact: () =>
      guard(async () =>
        toImpact(await transport.request<ApiImpact>({ method: 'GET', path: '/cupid/impact' })),
      ),
    dispose: () => controller.abort(),
  };
}
