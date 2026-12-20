import { useIsFocused } from 'expo-router';

import { ConversationsScreen } from '@/features/chat';

export default function MessagesRoute() {
  return <ConversationsScreen active={useIsFocused()} />;
}
