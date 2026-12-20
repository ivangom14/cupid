/** Claves de caché del chat. Sin importaciones (las usan `safety` y `chat` sin ciclos). La caché global se vacía al cambiar de ámbito. */
export const CHAT_LIST_KEY = ['chat', 'list'] as const;
export const CHAT_SUMMARY_KEY = ['chat', 'summary'] as const;
export const CHAT_DETAIL_ROOT = ['chat', 'detail'] as const;
export const CHAT_MESSAGES_ROOT = ['chat', 'messages'] as const;
export const chatDetailKey = (id: string) => ['chat', 'detail', id] as const;
export const chatMessagesKey = (id: string) => ['chat', 'messages', id] as const;
