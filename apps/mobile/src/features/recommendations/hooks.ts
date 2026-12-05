import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type { Recommendation } from '@/domain';

const KEY = ['recommendations'] as const;

export function useRecommendations() {
  const { recommendations } = useRepositories();
  return useQuery({ queryKey: KEY, queryFn: () => recommendations.list(), staleTime: Infinity });
}

export function useRespond() {
  const { recommendations } = useRepositories();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: 'accepted' | 'dismissed' }) =>
      recommendations.respond(id, decision),
    onSuccess: (updated) => {
      qc.setQueryData<Recommendation[]>(KEY, (old) =>
        old?.map((r) => (r.id === updated.id ? updated : r)),
      );
    },
  });
}
