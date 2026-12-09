import { AuthGate, LoginScreen } from '@/features/auth';

export default function Route() {
  return (
    <AuthGate allow={['landing', 'sessionExpired']}>
      <LoginScreen />
    </AuthGate>
  );
}
