import { BlockedPeopleScreen, SafetyGate } from '@/features/safety';

export default function Route() {
  return (
    <SafetyGate>
      <BlockedPeopleScreen />
    </SafetyGate>
  );
}
