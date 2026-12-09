import { AppGate } from '@/features/auth';
import { SwipeTutorial } from '@/features/onboarding';

export default function Route() {
  return (
    <AppGate>
      <SwipeTutorial />
    </AppGate>
  );
}
