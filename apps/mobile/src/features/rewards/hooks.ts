import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type { RewardHistoryPage, RewardsOverview } from '@/domain/rewards';

/** Las claves no llevan la cuenta: la caché global se vacía al cambiar de ámbito. */
export const REWARDS_KEY = ['rewards', 'overview'] as const;
export const DISCOVER_KEY = ['rewards', 'discover'] as const;
export const REWARD_HISTORY_KEY = ['rewards', 'history'] as const;
export const rewardKey = (id: string) => ['rewards', 'detail', id] as const;

const none = () => Promise.reject(new Error('No rewards source.'));

/** Repositorio de recompensas (solo cuentas); `undefined` en la demo. */
export function useRewardsRepository() {
  return useRepositories().rewards;
}

export function useRewards(enabled = true) {
  const repo = useRewardsRepository();
  return useQuery({
    queryKey: REWARDS_KEY,
    queryFn: () => (repo ? repo.getRewards() : none()),
    enabled: enabled && repo !== undefined,
    staleTime: 30_000,
  });
}

export function useRewardDetail(rewardId: string) {
  const repo = useRewardsRepository();
  return useQuery({
    queryKey: rewardKey(rewardId),
    queryFn: () => (repo ? repo.getReward(rewardId) : none()),
    enabled: repo !== undefined,
    staleTime: 30_000,
  });
}

export function useRewardHistory() {
  const repo = useRewardsRepository();
  return useInfiniteQuery({
    queryKey: REWARD_HISTORY_KEY,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }): Promise<RewardHistoryPage> =>
      repo ? repo.getHistory(pageParam) : none(),
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    enabled: repo !== undefined,
    staleTime: 30_000,
  });
}

/** Si falla no se avisa: se reintenta en silencio más tarde. */
export function useDiscover() {
  const repo = useRewardsRepository();
  return useQuery({
    queryKey: DISCOVER_KEY,
    queryFn: () => (repo ? repo.discover() : none()),
    enabled: repo !== undefined,
    staleTime: 60_000,
    refetchInterval: (q) => (q.state.status === 'error' ? 30_000 : false),
  });
}

export function useSpotlightParticipation() {
  const repo = useRewardsRepository();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (participate: boolean) =>
      repo ? repo.setSpotlightParticipation(participate) : none(),
    onSuccess: (spotlight) => {
      qc.setQueryData<RewardsOverview>(REWARDS_KEY, (old) => old && { ...old, spotlight });
      void qc.invalidateQueries({ queryKey: REWARDS_KEY });
      void qc.invalidateQueries({ queryKey: DISCOVER_KEY });
      qc.removeQueries({ queryKey: ['reputation', 'cupid'] });
    },
  });
}
