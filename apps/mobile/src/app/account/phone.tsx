import { AccountGate } from '@/features/auth';
import { PhoneMethodScreen } from '@/features/account';

export default function Route() {
  return (
    <AccountGate>
      <PhoneMethodScreen />
    </AccountGate>
  );
}
