import { AppGate } from '@/features/auth';
import { ProfileSetupWizard } from '@/features/profile-editor';

export default function Route() {
  return (
    <AppGate>
      <ProfileSetupWizard />
    </AppGate>
  );
}
