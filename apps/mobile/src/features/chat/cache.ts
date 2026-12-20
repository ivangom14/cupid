import type { InfiniteData, QueryClient } from '@tanstack/react-query';

import type { ConversationPage } from '@/domain/chat';

import { CHAT_LIST_KEY, CHAT_SUMMARY_KEY, chatDetailKey, chatMessagesKey } from './keys';

export const refreshLists = (qc: QueryClient) => {
  void qc.invalidateQueries({ queryKey: CHAT_LIST_KEY });
  void qc.invalidateQueries({ queryKey: CHAT_SUMMARY_KEY });
};

/** Quita una conversación de las cachés (bloqueo, 410): nada de lo suyo queda en pantalla. */
export function dropConversation(qc: QueryClient, id: string): void {
  qc.setQueryData<InfiniteData<ConversationPage>>(CHAT_LIST_KEY, (data) =>
    data
      ? {
          ...data,
          pages: data.pages.map((p) => ({ ...p, items: p.items.filter((c) => c.id !== id) })),
        }
      : data,
  );
  qc.removeQueries({ queryKey: chatMessagesKey(id) });
  qc.removeQueries({ queryKey: chatDetailKey(id) });
  refreshLists(qc);
}
