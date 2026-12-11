import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useContext } from 'react';

import { clearLocalProfileData, readLocalProfileData } from '@/data/localImport';
import { scopeId } from '@/data/storageScope';
import { AuthContext } from '@/session/authContext';

/**
 * Oferta de importar los datos locales anteriores a la Fase 4 (solo cuentas, con el perfil del
 * servidor sin empezar). `data` es `null` si no hay nada que importar.
 */
export function useLocalImport(enabled: boolean) {
  const scope = useContext(AuthContext)?.scope ?? null;
  const client = useQueryClient();
  const active = enabled && scope?.kind === 'account';
  const key = ['me', 'local-import', scope ? scopeId(scope) : null] as const;
  const query = useQuery({
    queryKey: key,
    enabled: active,
    queryFn: () => (scope ? readLocalProfileData(scope) : Promise.resolve(null)),
    staleTime: Infinity,
    gcTime: 0,
  });
  const clear = useCallback(async () => {
    if (scope) await clearLocalProfileData(scope);
    client.setQueryData(key, null);
    // key es estable por valor
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scope, client]);
  return { data: active ? (query.data ?? null) : null, loading: active && query.isPending, clear };
}
