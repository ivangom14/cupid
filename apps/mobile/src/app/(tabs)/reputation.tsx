import { useIsFocused } from 'expo-router';

import { ReputationScreen } from '@/features/reputation';

/** Pestaña «Ranking» (Fase 10): nivel, posición, insignias y evolución del Cupido. */
export default function ReputationTab() {
  return <ReputationScreen inTab active={useIsFocused()} />;
}
