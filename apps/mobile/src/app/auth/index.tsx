import { AuthGate, LandingScreen } from '@/features/auth';

export default function Route() {
  return (
    <AuthGate allow={['landing']}>
      <LandingScreen />
    </AuthGate>
  );
}
