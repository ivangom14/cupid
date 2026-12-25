import type { Repositories } from '../repositories';
import {
  createApiMyProfileRepository,
  type ApiMyProfileRepository,
} from './apiMyProfileRepository';
import { createApiCupidRepository, type ApiCupidRepository } from './apiCupidRepository';
import {
  createApiConnectionsRepository,
  type ApiConnectionsRepository,
} from './apiConnectionsRepository';
import { createApiChatRepository, type ApiChatRepository } from './apiChatRepository';
import { createApiSafetyRepository, type ApiSafetyRepository } from './apiSafetyRepository';
import {
  createApiReputationRepository,
  type ApiReputationRepository,
} from './apiReputationRepository';
import { createApiRewardsRepository, type ApiRewardsRepository } from './apiRewardsRepository';
import {
  createApiNotificationsRepository,
  type ApiNotificationsRepository,
} from './apiNotificationsRepository';
import type { ApiTransport } from './transport';

export { createApiTransport, type ApiTransport } from './transport';
export { createApiMyProfileRepository, type ApiMyProfileRepository };
export { createApiCupidRepository, type ApiCupidRepository } from './apiCupidRepository';
export { createApiConnectionsRepository, type ApiConnectionsRepository };
export { createApiSafetyRepository, type ApiSafetyRepository };
export { createApiChatRepository, type ApiChatRepository };
export { createApiReputationRepository, type ApiReputationRepository };
export { createApiRewardsRepository, type ApiRewardsRepository };
export { createApiNotificationsRepository, type ApiNotificationsRepository };
export { isSuspendedError } from './errors';

export interface ApiRepositories extends Repositories {
  me: ApiMyProfileRepository;
  cupidAssignments: ApiCupidRepository;
  connections: ApiConnectionsRepository;
  safety: ApiSafetyRepository;
  chat: ApiChatRepository;
  reputation: ApiReputationRepository;
  rewards: ApiRewardsRepository;
  notifications: ApiNotificationsRepository;
  /** Cancela todo lo que esté en vuelo (cierre de sesión o cambio de cuenta). */
  dispose(): void;
}

/**
 * Repositorios de una cuenta. «Para ti», las decisiones y las conexiones vienen del servidor
 * (`connections`, Fase 7) y Cupido usa las asignaciones del servidor (Fase 5); nunca datos ficticios.
 * `recommendations` (demo) queda vacío y sin escritura en cuentas.
 */
export function createApiRepositories(transport: ApiTransport): ApiRepositories {
  const me = createApiMyProfileRepository(transport);
  const cupidAssignments = createApiCupidRepository(transport);
  const connections = createApiConnectionsRepository(transport);
  const safety = createApiSafetyRepository(transport);
  const chat = createApiChatRepository(transport);
  const reputation = createApiReputationRepository(transport);
  const rewards = createApiRewardsRepository(transport);
  const notifications = createApiNotificationsRepository(transport);
  return {
    me,
    safety,
    cupidAssignments,
    connections,
    chat,
    reputation,
    rewards,
    notifications,
    cupid: {
      getPairs: async () => ({ items: [], nextCursor: null }),
      submitEvaluation: async () => ({ accepted: false }),
    },
    recommendations: {
      list: async () => [],
      respond: () => Promise.reject(new Error('No recommendations available.')),
    },
    profile: {
      getMe: () => Promise.reject(new Error('Not available for accounts.')),
    },
    dispose: () => {
      me.dispose();
      cupidAssignments.dispose();
      connections.dispose();
      safety.dispose();
      chat.dispose();
      reputation.dispose();
      rewards.dispose();
      notifications.dispose();
    },
  };
}
