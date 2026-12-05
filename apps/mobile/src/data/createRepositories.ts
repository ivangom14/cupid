import type { Env } from '@/config/env';

import { createMockRepositories, type MockOptions } from './mock';
import type { Repositories } from './repositories';

export function createRepositories(
  env: Pick<Env, 'dataSource'>,
  mockOptions?: MockOptions,
): Repositories {
  switch (env.dataSource) {
    case 'mock':
      return createMockRepositories(mockOptions);
    case 'api':
      throw new Error(
        'EXPO_PUBLIC_DATA_SOURCE=api is not implemented in phase 1. Use "mock" for now.',
      );
  }
}
