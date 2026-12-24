import { AppGate } from '@/features/auth';
import { RewardHistoryScreen } from '@/features/rewards';

export default function Route() {
  return (
    <AppGate>
      <RewardHistoryScreen />
    </AppGate>
  );
}
