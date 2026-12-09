import { AccountGate } from '@/features/auth';
import { ChangePasswordScreen } from '@/features/account';

export default function Route() {
  return (
    <AccountGate>
      <ChangePasswordScreen />
    </AccountGate>
  );
}
