import { AuthGate, AccountDisabledScreen } from '@/features/auth';

export default function Route() {
  return (
    <AuthGate allow={['accountDisabled']}>
      <AccountDisabledScreen />
    </AuthGate>
  );
}
