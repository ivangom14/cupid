import { AppGate } from '@/features/auth';
import { RankingScreen } from '@/features/reputation';

export default function Route() {
  return (
    <AppGate>
      <RankingScreen />
    </AppGate>
  );
}
