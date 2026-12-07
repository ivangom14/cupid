import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type { Recommendation } from '@/domain';

const KEY = ['recommendations'] as const;

export type RecommendationDecision = 'accepted' | 'dismissed' | 'pending';

export function useRecommendations() {
  const { recommendations } = useRepositories();
  return useQuery({ queryKey: KEY, queryFn: () => recommendations.list(), staleTime: Infinity });
}

/** `pending` devuelve la propuesta a «Nuevas» (deshacer o recuperar una descartada). */
export function useRespond() {
  const { recommendations } = useRepositories();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: RecommendationDecision }) =>
      recommendations.respond(id, decision),
    onSuccess: (updated) => {
      qc.setQueryData<Recommendation[]>(KEY, (old) =>
        old?.map((r) => (r.id === updated.id ? updated : r)),
      );
    },
  });
}

/** Más apoyo comunitario primero; a igualdad se conserva el orden original (orden estable). */
export function sortBySupport(items: readonly Recommendation[]): Recommendation[] {
  return items
    .map((rec, position) => ({ rec, position }))
    .sort(
      (a, b) =>
        b.rec.communitySupport.supporters - a.rec.communitySupport.supporters ||
        a.position - b.position,
    )
    .map(({ rec }) => rec);
}
