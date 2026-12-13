import { useInfiniteQuery, useMutation, useQuery } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type { EvaluationInput } from '@/domain';

import { ACTIVITY_KEY } from './evaluationQueue';

export function usePairs() {
  const { cupid } = useRepositories();
  return useInfiniteQuery({
    queryKey: ['cupid', 'pairs'],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => cupid.getPairs(pageParam),
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    staleTime: Infinity,
  });
}

export function useSubmitEvaluation() {
  const { cupid } = useRepositories();
  return useMutation({ mutationFn: (input: EvaluationInput) => cupid.submitEvaluation(input) });
}

/**
 * Actividad propia como Cupido (solo cuentas): siempre del servidor. La clave no lleva la cuenta
 * porque la caché global se vacía al cambiar de ámbito (`ScopedProviders`); los contadores solo
 * cambian con una confirmación del servidor (recibo de la evaluación o recarga).
 */
export function useCupidActivity(enabled = true) {
  const { cupidAssignments } = useRepositories();
  return useQuery({
    queryKey: ACTIVITY_KEY,
    queryFn: () =>
      cupidAssignments
        ? cupidAssignments.getActivity()
        : Promise.reject(new Error('No activity source.')),
    enabled: enabled && cupidAssignments !== undefined,
    staleTime: 30_000,
  });
}
