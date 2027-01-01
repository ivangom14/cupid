import { ConsentHistoryScreen } from '@/features/account';
import { AccountGate } from '@/features/auth';

export default function Route() {
  return (
    <AccountGate>
      <ConsentHistoryScreen />
    </AccountGate>
  );
}
