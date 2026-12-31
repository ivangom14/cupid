import { AccountGate } from '@/features/auth';
import { AddEmailScreen } from '@/features/account';

export default function Route() {
  return (
    <AccountGate>
      <AddEmailScreen />
    </AccountGate>
  );
}
