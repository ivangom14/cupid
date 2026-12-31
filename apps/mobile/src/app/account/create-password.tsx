import { AccountGate } from '@/features/auth';
import { CreatePasswordScreen } from '@/features/account';

export default function Route() {
  return (
    <AccountGate>
      <CreatePasswordScreen />
    </AccountGate>
  );
}
