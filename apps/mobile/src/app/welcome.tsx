import { AppGate } from '@/features/auth';
import { WelcomeScreen } from '@/features/onboarding';

export default function Route() {
  return (
    <AppGate>
      <WelcomeScreen />
    </AppGate>
  );
}
