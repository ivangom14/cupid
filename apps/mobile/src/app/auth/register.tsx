import { AuthGate, RegisterScreen } from '@/features/auth';

export default function Route() {
  return (
    <AuthGate allow={['landing']}>
      <RegisterScreen />
    </AuthGate>
  );
}
