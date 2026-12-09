import { AuthGate, SessionExpiredScreen } from '@/features/auth';

export default function Route() {
  return (
    <AuthGate allow={['sessionExpired']}>
      <SessionExpiredScreen />
    </AuthGate>
  );
}
