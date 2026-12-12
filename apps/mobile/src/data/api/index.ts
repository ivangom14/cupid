import type { Repositories } from '../repositories';
import {
  createApiMyProfileRepository,
  type ApiMyProfileRepository,
} from './apiMyProfileRepository';
import { createApiCupidRepository, type ApiCupidRepository } from './apiCupidRepository';
import type { ApiTransport } from './transport';

export { createApiTransport, type ApiTransport } from './transport';
export { createApiMyProfileRepository, type ApiMyProfileRepository };
export { createApiCupidRepository, type ApiCupidRepository } from './apiCupidRepository';

export interface ApiRepositories extends Repositories {
  me: ApiMyProfileRepository;
  cupidAssignments: ApiCupidRepository;
  /** Cancela todo lo que esté en vuelo (cierre de sesión o cambio de cuenta). */
  dispose(): void;
}

/**
 * Repositorios de una cuenta. «Para ti» devuelve una lista vacía REAL (aún no hay
 * recomendaciones: Fase 7) y Cupido usa las asignaciones del servidor (Fase 5); nunca datos ficticios.
 */
export function createApiRepositories(transport: ApiTransport): ApiRepositories {
  const me = createApiMyProfileRepository(transport);
  const cupidAssignments = createApiCupidRepository(transport);
  return {
    me,
    cupidAssignments,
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
    },
  };
}
