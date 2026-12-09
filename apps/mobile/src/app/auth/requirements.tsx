import { AuthGate, RequirementsScreen } from '@/features/auth';

export default function Route() {
  return (
    <AuthGate allow={['requirements']}>
      <RequirementsScreen />
    </AuthGate>
  );
}
