import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type { ConnectionPage, ConnectionReceipt, RecommendationList } from '@/domain/connections';

import { getDecisionRunner } from './decisionQueue';

/** Las claves no llevan la cuenta: la caché global se vacía al cambiar de ámbito (`ScopedProviders`). */
export const FEED_KEY = ['connections', 'feed'] as const;
export const CONNECTIONS_KEY = ['connections', 'list'] as const;
export const connectionKey = (id: string) => ['connections', 'detail', id] as const;
export const IMPACT_KEY = ['connections', 'impact'] as const;

/** Repositorio de conexiones (solo cuentas); `undefined` en la demo. */
export function useConnectionsRepository() {
  return useRepositories().connections;
}

export function useConnectionList(enabled = true) {
  const repo = useConnectionsRepository();
  return useInfiniteQuery({
    queryKey: CONNECTIONS_KEY,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }): Promise<ConnectionPage> =>
      repo ? repo.listConnections(pageParam) : Promise.reject(new Error('No connections source.')),
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    enabled: enabled && repo !== undefined,
    staleTime: 15_000,
  });
}

export function useConnection(id: string | null) {
  const repo = useConnectionsRepository();
  return useQuery({
    queryKey: connectionKey(id ?? ''),
    queryFn: () =>
      repo && id ? repo.getConnection(id) : Promise.reject(new Error('No connections source.')),
    enabled: repo !== undefined && id !== null,
    staleTime: 15_000,
  });
}

/** «Finalizar conexión»: idempotente (un `operationId`); retira la conexión de las listas. */
export function useEndConnection() {
  const repo = useConnectionsRepository();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string): Promise<ConnectionReceipt> =>
      repo ? getDecisionRunner(repo).end(id) : Promise.reject(new Error('No connections source.')),
    onSuccess: (_receipt, id) => {
      void qc.invalidateQueries({ queryKey: CONNECTIONS_KEY });
      void qc.invalidateQueries({ queryKey: connectionKey(id) });
      void qc.invalidateQueries({ queryKey: IMPACT_KEY });
    },
  });
}

/** Impacto propio como Cupido (solo cuentas): cifras agregadas del servidor. */
export function useCupidImpact(enabled = true) {
  const repo = useConnectionsRepository();
  return useQuery({
    queryKey: IMPACT_KEY,
    queryFn: () => (repo ? repo.getImpact() : Promise.reject(new Error('No impact source.'))),
    enabled: enabled && repo !== undefined,
    staleTime: 30_000,
  });
}

/** Quita una recomendación del feed en caché (p. ej. ya convertida en conexión). */
export function dropFromFeed(list: RecommendationList | undefined, id: string) {
  return list ? { ...list, items: list.items.filter((r) => r.id !== id) } : list;
}
