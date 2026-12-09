import { AppGate } from '@/features/auth';
import { ProfilePreviewScreen } from '@/features/profile-editor';

export default function Route() {
  return (
    <AppGate>
      <ProfilePreviewScreen />
    </AppGate>
  );
}
