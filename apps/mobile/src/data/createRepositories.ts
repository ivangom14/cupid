import type { Env } from '@/config/env';

import { createApiRepositories, type ApiTransport } from './api';
import { createMockRepositories, type MockOptions } from './mock';
import type { Repositories } from './repositories';

export interface CreateRepositoriesOptions extends MockOptions {
  /** Transporte autenticado (obligatorio para el ámbito de una cuenta). */
  transport?: ApiTransport;
}

/**
 * Fuente de datos por ámbito (Fase 4): `demo` ⇒ mock local; cuenta ⇒ API. Una cuenta NUNCA usa el
 * mock, ni siquiera con `EXPO_PUBLIC_DATA_SOURCE=mock`, y nunca se recurre al mock si la API falla.
 */
export function createRepositories(
  env: Pick<Env, 'dataSource'>,
  options: CreateRepositoriesOptions = {},
): Repositories {
  const { transport, ...mockOptions } = options;
  if (options.scope?.kind === 'account') {
    if (!transport) throw new Error('Account repositories need an authenticated API transport.');
    return createApiRepositories(transport);
  }
  if (options.scope?.kind === 'demo' || env.dataSource === 'mock') {
    return createMockRepositories(mockOptions);
  }
  throw new Error('No storage scope: repositories need a demo or account scope.');
}
