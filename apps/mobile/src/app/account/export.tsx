import { DataExportScreen } from '@/features/account';
import { AccountGate } from '@/features/auth';

export default function Route() {
  return (
    <AccountGate>
      <DataExportScreen />
    </AccountGate>
  );
}
