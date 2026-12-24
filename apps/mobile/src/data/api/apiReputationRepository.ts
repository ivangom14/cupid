// Repositorio de reputación, insignias, clasificación y valoración privada (Fase 10, cuentas).
// El servidor calcula todo; aquí solo se pide y se envía. Tras `dispose` ninguna petición sale ni
// resuelve (cierre de sesión / cambio de cuenta). Nunca recurre al mock.
import type {
  BadgeCatalog,
  Feedback,
  MyReputation,
  PublicCupidReputation,
  RankingPage,
  RankingParticipationIn,
  RankingStatus,
  RecommendationFeedbackIn,
  RecommendationFeedbackView,
  ReputationHistory,
} from '@/contracts/api.generated';
import { AuthError } from '@/domain/auth/types';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { ReputationError, type ReputationFailureCode } from '@/domain/reputation';

import type { ReputationRepository } from '../repositories';
import type { ApiTransport } from './transport';

const enc = encodeURIComponent;

const CODES: readonly ReputationFailureCode[] = [
  'cupid_role_required',
  'cupid_not_found',
  'match_not_found',
  'match_unavailable',
  'invalid_cursor',
  'rate_limited',
];

/**
 * Errores por `code` (o 429 sin código); 5xx/408/red ⇒ `ConnectionError` (recuperable). Los 403 de
 * suspensión o restricción pasan tal cual (el transporte avisa).
 */
export function translateReputationError(error: unknown): unknown {
  if (!(error instanceof AuthError)) return error;
  const f = error.failure;
  if (f.kind !== 'api') return new ConnectionError(f.kind);
  const code = CODES.find((c) => c === (f.code as string));
  if (code) return new ReputationError(code, f.retryAfterSeconds ?? null);
  if (f.status === 429) return new ReputationError('rate_limited', f.retryAfterSeconds ?? null);
  if (f.status === 410) return new ReputationError('match_unavailable');
  if (f.status >= 500 || f.status === 408) return new ConnectionError('unavailable');
  return error;
}

export interface ApiReputationRepository extends ReputationRepository {
  dispose(): void;
}

export function createApiReputationRepository(transport: ApiTransport): ApiReputationRepository {
  const controller = new AbortController();
  const guard = async <T>(spec: Parameters<ApiTransport['request']>[0]): Promise<T> => {
    if (controller.signal.aborted) throw new ScopeDisposedError();
    let result: T;
    try {
      result = await transport.request<T>(spec);
    } catch (error) {
      if (controller.signal.aborted) throw new ScopeDisposedError();
      throw translateReputationError(error);
    }
    if (controller.signal.aborted) throw new ScopeDisposedError();
    return result;
  };
  const get = <T>(path: string) => guard<T>({ method: 'GET', path });
  const put = <T>(path: string, body: RankingParticipationIn | RecommendationFeedbackIn) =>
    guard<T>({ method: 'PUT', path, body });
  const feedback = (matchId: string) => `/matches/${enc(matchId)}/recommendation-feedback`;

  return {
    getReputation: () => get<MyReputation>('/cupid/reputation'),
    getHistory: () => get<ReputationHistory>('/cupid/reputation/history'),
    setRankingParticipation: (participate: boolean) =>
      put<RankingStatus>('/cupid/reputation/ranking-participation', { participate }),
    getBadges: () => get<BadgeCatalog>('/cupid/badges'),
    getRanking: (cursor) =>
      get<RankingPage>(cursor ? `/cupid/ranking?cursor=${enc(cursor)}` : '/cupid/ranking'),
    getCupid: (handle) => get<PublicCupidReputation>(`/cupid/ranking/${enc(handle)}`),
    getFeedback: (matchId) => get<RecommendationFeedbackView>(feedback(matchId)),
    sendFeedback: (matchId: string, value: Feedback) =>
      put<RecommendationFeedbackView>(feedback(matchId), { value }),
    dispose: () => controller.abort(),
  };
}
