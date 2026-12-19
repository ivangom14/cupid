import { useIsFocused } from 'expo-router';

import { RecommendationsScreen } from '@/features/recommendations';

export default function RecommendationsRoute() {
  return <RecommendationsScreen active={useIsFocused()} />;
}
