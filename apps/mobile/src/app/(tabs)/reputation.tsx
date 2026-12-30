import { useIsFocused } from 'expo-router';

import { ReputationScreen } from '@/features/reputation';

/** Pestaña «Logros» (Fase 10, rediseño R3): nivel, camino, insignias y clasificación del Cupido. */
export default function ReputationTab() {
  return <ReputationScreen inTab active={useIsFocused()} />;
}
