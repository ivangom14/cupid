import { AppGate } from '@/features/auth';
import { NotificationsScreen } from '@/features/notifications';

export default function Route() {
  return (
    <AppGate>
      <NotificationsScreen />
    </AppGate>
  );
}
