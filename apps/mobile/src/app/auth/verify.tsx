import { AuthGate, VerifyEmailScreen } from '@/features/auth';

export default function Route() {
  return (
    <AuthGate allow={['landing', 'verifyEmail']}>
      <VerifyEmailScreen />
    </AuthGate>
  );
}
