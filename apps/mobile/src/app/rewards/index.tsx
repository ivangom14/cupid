import { useIsFocused } from 'expo-router';

import { AppGate } from '@/features/auth';
import { RewardsScreen } from '@/features/rewards';

export default function Route() {
  const focused = useIsFocused();
  return (
    <AppGate>
      <RewardsScreen active={focused} />
    </AppGate>
  );
}
