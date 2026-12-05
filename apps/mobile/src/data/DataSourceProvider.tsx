import { createContext, useContext, useMemo, type ReactNode } from 'react';

import { getEnv } from '@/config/env';

import { createRepositories } from './createRepositories';
import type { Repositories } from './repositories';

const DataSourceContext = createContext<Repositories | null>(null);

export function DataSourceProvider({
  children,
  repositories,
}: {
  children: ReactNode;
  /** Inject repositories (tests); otherwise chosen from env. */
  repositories?: Repositories;
}) {
  const value = useMemo(() => repositories ?? createRepositories(getEnv()), [repositories]);
  return <DataSourceContext.Provider value={value}>{children}</DataSourceContext.Provider>;
}

export function useRepositories(): Repositories {
  const ctx = useContext(DataSourceContext);
  if (!ctx) throw new Error('useRepositories must be used inside <DataSourceProvider>');
  return ctx;
}
