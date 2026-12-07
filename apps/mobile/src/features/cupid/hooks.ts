import { useInfiniteQuery, useMutation } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type { EvaluationInput } from '@/domain';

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

export function useRetractEvaluation() {
  const { cupid } = useRepositories();
  return useMutation({ mutationFn: (pairId: string) => cupid.retractEvaluation(pairId) });
}
