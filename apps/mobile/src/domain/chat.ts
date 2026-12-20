// Fase 9: chat privado entre matches. Tipos de dominio de la app (no los de la API): solo lo que la
// interfaz necesita. Nunca ids de cuenta ni nada del origen del match (Cupidos, votos, evaluaciones).
import type { PublicProfile } from './types';

/** Longitud máxima de un mensaje (política `chat-1`; el servidor normaliza y vuelve a comprobar). */
export const MESSAGE_MAX_CHARS = 2000;
/** Se muestra el contador cuando faltan este número de caracteres o menos. */
export const MESSAGE_COUNTER_THRESHOLD = 200;

export type ChatFailureCode =
  | 'conversation_not_found'
  | 'conversation_unavailable'
  | 'message_empty'
  | 'message_too_long'
  | 'client_message_id_reused'
  | 'rate_limited'
  | 'validation_failed';

/** Error tipado del chat: nunca lleva el texto del servidor (`detail`) ni el del mensaje. */
export class ChatError extends Error {
  readonly code: ChatFailureCode;
  readonly retryAfterSeconds: number | null;
  constructor(code: ChatFailureCode, retryAfterSeconds: number | null = null) {
    super(`chat:${code}`);
    this.name = 'ChatError';
    this.code = code;
    this.retryAfterSeconds = retryAfterSeconds;
    Object.setPrototypeOf(this, ChatError.prototype);
  }
}

export interface ChatLastMessage {
  preview: string;
  sentByMe: boolean;
  createdAt: string;
  seq: number;
}

/** Conversación en la lista: la otra persona (nombre de pila, edad y foto principal) y el último mensaje. */
export interface ConversationSummary {
  /** Es el id del match (y el de `/connections/[id]`). */
  id: string;
  profile: PublicProfile;
  lastMessage: ChatLastMessage | null;
  unreadCount: number;
  lastActivityAt: string;
}

export interface ConversationDetail {
  id: string;
  profile: PublicProfile;
  createdAt: string;
  lastSeq: number;
  myReadSeq: number;
  otherReadSeq: number;
  unreadCount: number;
}

export interface ConversationPage {
  items: ConversationSummary[];
  nextCursor: string | null;
}

export interface ConversationsSummary {
  unreadConversations: number;
  unreadMessages: number;
}

export interface ChatMessage {
  id: string;
  conversationId: string;
  /** Orden total dentro de la conversación (1..N, sin huecos). */
  seq: number;
  sentByMe: boolean;
  body: string;
  createdAt: string;
  /** Solo en los propios. */
  clientMessageId: string | null;
}

/** `items` en orden ascendente de `seq`. */
export interface MessagePage {
  items: ChatMessage[];
  hasMore: boolean;
}

export interface MessageQuery {
  before?: number;
  after?: number;
  limit?: number;
}

export interface MessageReceipt {
  message: ChatMessage;
  replayed: boolean;
}

export interface ReadState {
  myReadSeq: number;
  unreadCount: number;
}

/** Mensaje propio aún sin confirmar por el servidor (cola en memoria, por ámbito de cuenta). */
export interface PendingMessage {
  clientMessageId: string;
  conversationId: string;
  body: string;
  createdAt: string;
  status: 'sending' | 'failed';
  /** Código del fallo (solo con `failed`), para el texto. */
  failure: ChatFailureCode | 'network' | 'restricted' | 'unknown' | null;
}

/** Texto que se puede enviar: no vacío (sin solo espacios) y dentro del límite. */
export function canSend(text: string): boolean {
  return text.trim().length > 0 && text.length <= MESSAGE_MAX_CHARS;
}

/** Une mensajes por `id` (y por `clientMessageId` frente a los propios ya conocidos), ordenados por `seq`. */
export function mergeMessages(
  current: readonly ChatMessage[],
  incoming: readonly ChatMessage[],
): ChatMessage[] {
  const byId = new Map<string, ChatMessage>();
  for (const m of current) byId.set(m.id, m);
  for (const m of incoming) byId.set(m.id, m);
  return [...byId.values()].sort((a, b) => a.seq - b.seq);
}
