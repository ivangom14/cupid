import { AppGate } from '@/features/auth';
import { SettingsScreen } from '@/features/notifications';

export default function Route() {
  return (
    <AppGate>
      <SettingsScreen />
    </AppGate>
  );
}
