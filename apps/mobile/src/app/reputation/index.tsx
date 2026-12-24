import { AppGate } from '@/features/auth';
import { ReputationScreen } from '@/features/reputation';

export default function Route() {
  return (
    <AppGate>
      <ReputationScreen />
    </AppGate>
  );
}
