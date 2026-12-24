import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type { Feedback, RankingPage } from '@/domain/reputation';

/** Las claves no llevan la cuenta: la caché global se vacía al cambiar de ámbito (`ScopedProviders`). */
export const REPUTATION_KEY = ['reputation', 'me'] as const;
export const HISTORY_KEY = ['reputation', 'history'] as const;
export const BADGES_KEY = ['reputation', 'badges'] as const;
export const RANKING_KEY = ['reputation', 'ranking'] as const;
export const cupidKey = (handle: string) => ['reputation', 'cupid', handle] as const;
export const feedbackKey = (matchId: string) => ['reputation', 'feedback', matchId] as const;

const none = () => Promise.reject(new Error('No reputation source.'));

/** Repositorio de reputación (solo cuentas); `undefined` en la demo. */
export function useReputationRepository() {
  return useRepositories().reputation;
}

export function useMyReputation() {
  const repo = useReputationRepository();
  return useQuery({
    queryKey: REPUTATION_KEY,
    queryFn: () => (repo ? repo.getReputation() : none()),
    enabled: repo !== undefined,
    staleTime: 30_000,
  });
}

export function useReputationHistory() {
  const repo = useReputationRepository();
  return useQuery({
    queryKey: HISTORY_KEY,
    queryFn: () => (repo ? repo.getHistory() : none()),
    enabled: repo !== undefined,
    staleTime: 60_000,
  });
}

export function useBadges(enabled = true) {
  const repo = useReputationRepository();
  return useQuery({
    queryKey: BADGES_KEY,
    queryFn: () => (repo ? repo.getBadges() : none()),
    enabled: enabled && repo !== undefined,
    staleTime: 60_000,
  });
}

export function useRanking() {
  const repo = useReputationRepository();
  return useInfiniteQuery({
    queryKey: RANKING_KEY,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }): Promise<RankingPage> => (repo ? repo.getRanking(pageParam) : none()),
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    enabled: repo !== undefined,
    staleTime: 60_000,
  });
}

/** Tarjeta pública (por clasificación o por «Descubrir Cupidos»): la sirve `/cupid/public`. */
export function usePublicCupid(handle: string) {
  const repo = useRepositories().rewards;
  return useQuery({
    queryKey: cupidKey(handle),
    queryFn: () => (repo ? repo.getPublicCupid(handle) : none()),
    enabled: repo !== undefined,
    staleTime: 30_000,
  });
}

/** Alta o baja voluntaria de la clasificación; se refresca con la respuesta del servidor. */
export function useRankingParticipation() {
  const repo = useReputationRepository();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (participate: boolean) =>
      repo ? repo.setRankingParticipation(participate) : none(),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: REPUTATION_KEY });
      void qc.resetQueries({ queryKey: RANKING_KEY });
      void qc.removeQueries({ queryKey: ['reputation', 'cupid'] });
      // El alias puede rotar: la lista de «Descubrir» y las recompensas se piden de nuevo.
      void qc.invalidateQueries({ queryKey: ['rewards'] });
    },
  });
}

export function useRecommendationFeedback(matchId: string) {
  const repo = useReputationRepository();
  return useQuery({
    queryKey: feedbackKey(matchId),
    queryFn: () => (repo ? repo.getFeedback(matchId) : none()),
    enabled: repo !== undefined,
    staleTime: 30_000,
  });
}

export function useSendFeedback(matchId: string) {
  const repo = useReputationRepository();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (value: Feedback) => (repo ? repo.sendFeedback(matchId, value) : none()),
    onSuccess: (view) => qc.setQueryData(feedbackKey(matchId), view),
  });
}
