import type { Repositories } from '../repositories';
import {
  createApiMyProfileRepository,
  type ApiMyProfileRepository,
} from './apiMyProfileRepository';
import type { ApiTransport } from './transport';

export { createApiTransport, type ApiTransport } from './transport';
export { createApiMyProfileRepository, type ApiMyProfileRepository };

export interface ApiRepositories extends Repositories {
  me: ApiMyProfileRepository;
  /** Cancela todo lo que esté en vuelo (cierre de sesión o cambio de cuenta). */
  dispose(): void;
}

/**
 * Repositorios de una cuenta. Cupido y «Para ti» devuelven listas vacías REALES (aún no hay
 * emparejamiento: Fase 5); nunca datos ficticios.
 */
export function createApiRepositories(transport: ApiTransport): ApiRepositories {
  const me = createApiMyProfileRepository(transport);
  return {
    me,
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
    dispose: () => me.dispose(),
  };
}
