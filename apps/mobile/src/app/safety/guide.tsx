import { CommunityGuideScreen, SafetyGate } from '@/features/safety';

export default function Route() {
  return (
    <SafetyGate>
      <CommunityGuideScreen />
    </SafetyGate>
  );
}
