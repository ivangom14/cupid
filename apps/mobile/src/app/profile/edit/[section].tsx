import { useLocalSearchParams } from 'expo-router';

import { AppGate } from '@/features/auth';
import { ProfileSectionEditor } from '@/features/profile-editor';

export default function EditSectionRoute() {
  const { section } = useLocalSearchParams<{ section?: string }>();
  return (
    <AppGate>
      <ProfileSectionEditor section={section} />
    </AppGate>
  );
}
