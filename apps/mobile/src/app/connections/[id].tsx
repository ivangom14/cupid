import { useLocalSearchParams } from 'expo-router';

import { AppGate } from '@/features/auth';
import { ConnectionDetailScreen } from '@/features/connections';

export default function Route() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return (
    <AppGate>
      <ConnectionDetailScreen id={String(id)} />
    </AppGate>
  );
}
