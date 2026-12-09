import { AccountGate } from '@/features/auth';
import { AccountScreen } from '@/features/account';

export default function Route() {
  return (
    <AccountGate>
      <AccountScreen />
    </AccountGate>
  );
}
