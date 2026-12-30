import { useLocalSearchParams } from 'expo-router';

import { AppGate } from '@/features/auth';
import { RankingScreen } from '@/features/reputation';

/** `/reputation/ranking[?tab=discover]`: clasificación general o «Descubrir». */
export default function Route() {
  const { tab } = useLocalSearchParams<{ tab?: string }>();
  return (
    <AppGate>
      <RankingScreen initialTab={tab === 'discover' ? 'discover' : 'general'} />
    </AppGate>
  );
}
