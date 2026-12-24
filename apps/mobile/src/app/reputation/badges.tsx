import { AppGate } from '@/features/auth';
import { BadgesScreen } from '@/features/reputation';

export default function Route() {
  return (
    <AppGate>
      <BadgesScreen />
    </AppGate>
  );
}
