import { useLocalSearchParams } from 'expo-router';

import { AppGate } from '@/features/auth';
import { RewardDetailScreen } from '@/features/rewards';

export default function Route() {
  const { rewardId } = useLocalSearchParams<{ rewardId: string }>();
  return (
    <AppGate>
      <RewardDetailScreen rewardId={String(rewardId)} />
    </AppGate>
  );
}
