import { AuthGate, PhoneScreen } from '@/features/auth';

export default function Route() {
  return (
    <AuthGate allow={['landing', 'sessionExpired']}>
      <PhoneScreen />
    </AuthGate>
  );
}
