import { SafetyCenterScreen, SafetyGate } from '@/features/safety';

export default function Route() {
  return (
    <SafetyGate>
      <SafetyCenterScreen />
    </SafetyGate>
  );
}
