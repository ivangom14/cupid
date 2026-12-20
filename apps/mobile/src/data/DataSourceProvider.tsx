import { createContext, useContext, useState, type ReactNode } from 'react';

import { getEnv } from '@/config/env';
import type { StorageScope } from '@/domain/auth/types';
import { AuthContext } from '@/session/authContext';

import type { ApiTransport } from './api';
import { createRepositories } from './createRepositories';
import type { Repositories } from './repositories';
import { scopeId } from './storageScope';

const DataSourceContext = createContext<Repositories | null>(null);

type Disposable = Repositories & { dispose?: () => void };

/** Repositorios inertes para cuando no hay ámbito: ninguna lectura ni escritura llega a datos de usuario. */
function createInertRepositories(): Repositories {
  const fail = () => Promise.reject(new Error('No active storage scope.'));
  return {
    cupid: { getPairs: fail, submitEvaluation: fail },
    recommendations: { list: fail, respond: fail },
    profile: { getMe: fail },
    safety: {
      source: 'mock',
      getStatus: fail,
      getCenter: fail,
      listBlocks: fail,
      block: fail,
      unblock: fail,
      getCategories: fail,
      report: fail,
      listReports: fail,
      getMeasures: fail,
      appeal: fail,
    },
    me: {
      source: 'mock',
      getCatalog: fail,
      getMyProfile: fail,
      saveProfile: fail,
      updatePreferences: fail,
      getDraft: fail,
      saveDraft: fail,
      discardDraft: fail,
      listSamplePhotos: fail,
      searchLocalities: fail,
      listPhotos: fail,
      uploadPhoto: fail,
      updatePhotoCrop: fail,
      reorderPhotos: fail,
      deletePhoto: fail,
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
  // Opcional a propósito: sin proveedor de autenticación (pruebas aisladas) no hay transporte.
  const transport = useContext(AuthContext)?.transport;
  const [held, setHeld] = useState(() => build(id, transport));
  let current = held;
  if (held.id !== id || held.transport !== transport) {
    // Al cambiar de ámbito (o cerrar sesión) se cancela lo que la fuente anterior tuviera en
    // vuelo: una respuesta tardía de la cuenta anterior nunca llega a pintarse en la nueva.
    held.value.dispose?.();
    current = build(id, transport);
    setHeld(current);
  }
  return (
    <DataSourceContext.Provider value={repositories ?? current.value}>
      {children}
    </DataSourceContext.Provider>
  );
}

interface Held {
  id: string | null;
  transport: ApiTransport | undefined;
  value: Disposable;
}

function build(id: string | null, transport: ApiTransport | undefined): Held {
  if (id === null) return { id, transport, value: createInertRepositories() };
  const scoped: StorageScope =
    id === 'demo' ? { kind: 'demo' } : { kind: 'account', accountId: id };
  if (scoped.kind === 'account' && !transport) {
    return { id, transport, value: createInertRepositories() };
  }
  return { id, transport, value: createRepositories(getEnv(), { scope: scoped, transport }) };
}

export function useRepositories(): Repositories {
  const ctx = useContext(DataSourceContext);
  if (!ctx) throw new Error('useRepositories must be used inside <DataSourceProvider>');
  return ctx;
}

/**
 * Fuente del perfil propio sin lanzar fuera del proveedor: `api` (cuenta real), `mock` (demo) o
 * `null` (sin proveedor, p. ej. en pruebas de componentes). Sirve para ocultar la insignia «Demo».
 */
export function useDataSourceKind(): 'mock' | 'api' | null {
  return useContext(DataSourceContext)?.me.source ?? null;
}
