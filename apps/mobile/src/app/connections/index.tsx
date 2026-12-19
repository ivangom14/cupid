import { AppGate } from '@/features/auth';
import { ConnectionsScreen } from '@/features/connections';

export default function Route() {
  return (
    <AppGate>
      <ConnectionsScreen />
    </AppGate>
  );
}
