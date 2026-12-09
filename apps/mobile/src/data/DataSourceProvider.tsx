import { createContext, useContext, useMemo, type ReactNode } from 'react';

import { getEnv } from '@/config/env';
import type { StorageScope } from '@/domain/auth/types';

import { createRepositories } from './createRepositories';
import type { Repositories } from './repositories';
import { scopeId } from './storageScope';

const DataSourceContext = createContext<Repositories | null>(null);

/** Repositorios inertes para cuando no hay ámbito: ninguna lectura ni escritura llega a datos de usuario. */
function createInertRepositories(): Repositories {
  const fail = () => Promise.reject(new Error('No active storage scope.'));
  return {
    cupid: { getPairs: fail, submitEvaluation: fail },
    recommendations: { list: fail, respond: fail },
    profile: { getMe: fail },
    me: {
      getCatalog: fail,
      getMyProfile: fail,
      saveProfile: fail,
      updatePreferences: fail,
      getDraft: fail,
      saveDraft: fail,
      discardDraft: fail,
      listSamplePhotos: fail,
    },
  };
}

export function DataSourceProvider({
  children,
  repositories,
  scope,
}: {
  children: ReactNode;
  /** Inject repositories (tests); otherwise chosen from env. */
  repositories?: Repositories;
  /** Ámbito local (de `useAuth()`); los repositorios se recrean al cambiar. `null` = sin datos. */
  scope: StorageScope | null;
}) {
  const id = scope ? scopeId(scope) : null;
  const value = useMemo(() => {
    if (repositories) return repositories;
    if (id === null) return createInertRepositories();
    const scoped: StorageScope =
      id === 'demo' ? { kind: 'demo' } : { kind: 'account', accountId: id };
    return createRepositories(getEnv(), { scope: scoped });
  }, [repositories, id]);
  return <DataSourceContext.Provider value={value}>{children}</DataSourceContext.Provider>;
}

export function useRepositories(): Repositories {
  const ctx = useContext(DataSourceContext);
  if (!ctx) throw new Error('useRepositories must be used inside <DataSourceProvider>');
  return ctx;
}
