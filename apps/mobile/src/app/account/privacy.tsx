import { AccountGate } from '@/features/auth';
import { PrivacyScreen } from '@/features/account';

export default function Route() {
  return (
    <AccountGate>
      <PrivacyScreen />
    </AccountGate>
  );
}
