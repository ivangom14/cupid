// Repositorio de recompensas y «Descubrir Cupidos» (Fase 11, cuentas). El servidor decide qué se
// concede y quién aparece; aquí solo se consulta, se marcan como vistas las propias celebraciones y
// se activa o desactiva la participación. Tras `dispose` ninguna petición sale ni resuelve.
import type {
  DiscoverPage,
  PublicCupidReputation,
  RewardDetail,
  RewardHistoryPage,
  RewardsOverview,
  RewardsSeenIn,
  RewardsSeenOut,
  SpotlightParticipationIn,
  SpotlightStatus,
} from '@/contracts/api.generated';
import { AuthError } from '@/domain/auth/types';
import { ScopeDisposedError } from '@/domain/profile';
import { ReputationError } from '@/domain/reputation';

import type { RewardsRepository } from '../repositories';
import { translateReputationError } from './apiReputationRepository';
import type { ApiTransport } from './transport';

const enc = encodeURIComponent;

/** Mismos errores que la reputación, más `reward_not_found` (propio de las recompensas). */
function translate(error: unknown): unknown {
  if (error instanceof AuthError && error.failure.kind === 'api') {
    if ((error.failure.code as string) === 'reward_not_found') {
      return new ReputationError('reward_not_found');
    }
  }
  return translateReputationError(error);
}

export interface ApiRewardsRepository extends RewardsRepository {
  dispose(): void;
}

export function createApiRewardsRepository(transport: ApiTransport): ApiRewardsRepository {
  const controller = new AbortController();
  const guard = async <T>(spec: Parameters<ApiTransport['request']>[0]): Promise<T> => {
    if (controller.signal.aborted) throw new ScopeDisposedError();
    let result: T;
    try {
      result = await transport.request<T>(spec);
    } catch (error) {
      if (controller.signal.aborted) throw new ScopeDisposedError();
      throw translate(error);
    }
    if (controller.signal.aborted) throw new ScopeDisposedError();
    return result;
  };
  const get = <T>(path: string) => guard<T>({ method: 'GET', path });
  const put = <T>(path: string, body: RewardsSeenIn | SpotlightParticipationIn) =>
    guard<T>({ method: 'PUT', path, body });

  return {
    getRewards: () => get<RewardsOverview>('/cupid/rewards'),
    getReward: (rewardId) => get<RewardDetail>(`/cupid/rewards/${enc(rewardId)}`),
    getHistory: (cursor) =>
      get<RewardHistoryPage>(
        cursor ? `/cupid/rewards/history?cursor=${enc(cursor)}` : '/cupid/rewards/history',
      ),
    markSeen: (grantIds) => put<RewardsSeenOut>('/cupid/rewards/seen', { grantIds }),
    setSpotlightParticipation: (participate) =>
      put<SpotlightStatus>('/cupid/spotlight-participation', { participate }),
    discover: () => get<DiscoverPage>('/cupid/discover'),
    getPublicCupid: (handle) => get<PublicCupidReputation>(`/cupid/public/${enc(handle)}`),
    dispose: () => controller.abort(),
  };
}
