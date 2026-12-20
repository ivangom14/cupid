import { MyReportsScreen, SafetyGate } from '@/features/safety';

export default function Route() {
  return (
    <SafetyGate>
      <MyReportsScreen />
    </SafetyGate>
  );
}
