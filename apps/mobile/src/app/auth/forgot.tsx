import { AuthGate, ForgotPasswordScreen } from '@/features/auth';

export default function Route() {
  return (
    <AuthGate allow={['landing', 'sessionExpired']}>
      <ForgotPasswordScreen />
    </AuthGate>
  );
}
