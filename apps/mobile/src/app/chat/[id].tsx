import { useIsFocused, useLocalSearchParams } from 'expo-router';

import { AppGate } from '@/features/auth';
import { ConversationScreen } from '@/features/chat';

export default function ChatRoute() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return (
    <AppGate>
      <ChatInner id={String(id)} />
    </AppGate>
  );
}

function ChatInner({ id }: { id: string }) {
  return <ConversationScreen id={id} focused={useIsFocused()} />;
}
