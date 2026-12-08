import { useLocalSearchParams } from 'expo-router';

import { ProfileSectionEditor } from '@/features/profile-editor';

export default function EditSectionRoute() {
  const { section } = useLocalSearchParams<{ section?: string }>();
  return <ProfileSectionEditor section={section} />;
}
