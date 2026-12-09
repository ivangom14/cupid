import { AccountGate } from '@/features/auth';
import { DeleteAccountScreen } from '@/features/account';

export default function Route() {
  return (
    <AccountGate>
      <DeleteAccountScreen />
    </AccountGate>
  );
}
