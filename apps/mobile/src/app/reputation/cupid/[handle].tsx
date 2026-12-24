import { useLocalSearchParams } from 'expo-router';

import { AppGate } from '@/features/auth';
import { PublicCupidScreen } from '@/features/reputation';

export default function Route() {
  const { handle } = useLocalSearchParams<{ handle: string }>();
  return (
    <AppGate>
      <PublicCupidScreen handle={String(handle)} />
    </AppGate>
  );
}
