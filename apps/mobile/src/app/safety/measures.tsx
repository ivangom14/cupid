import { MeasuresScreen, SafetyGate } from '@/features/safety';

export default function Route() {
  return (
    <SafetyGate>
      <MeasuresScreen />
    </SafetyGate>
  );
}
