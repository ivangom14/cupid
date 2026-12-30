import { createApiRepositories, type ApiTransport } from './api';
import type { Repositories } from './repositories';

/**
 * Fuente de datos de la app (Fase 14): SIEMPRE la API de la cuenta. El modo demo y los datos
 * simulados se han retirado; `data/mock` solo existe como material de pruebas automatizadas.
 */
export function createRepositories(transport: ApiTransport): Repositories {
  return createApiRepositories(transport);
}
