import { useIsFocused } from 'expo-router';

import { CupidScreen } from '@/features/cupid';

export default function CupidRoute() {
  return <CupidScreen active={useIsFocused()} />;
}
