import { AccountGate } from '@/features/auth';
import { SessionsScreen } from '@/features/account';

export default function Route() {
  return (
    <AccountGate>
      <SessionsScreen />
    </AccountGate>
  );
}
