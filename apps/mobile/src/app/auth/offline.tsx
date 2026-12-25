import { AuthGate, OfflineScreen } from '@/features/auth';

export default function Route() {
  return (
    <AuthGate allow={['offline']}>
      <OfflineScreen />
    </AuthGate>
  );
}
