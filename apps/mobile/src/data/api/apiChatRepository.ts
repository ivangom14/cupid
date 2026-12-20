// Repositorio del chat contra la API (Fase 9, cuentas). El servidor decide todo (quién puede hablar,
// orden, contadores, lectura); aquí solo se pide, se confirma y se mapea a dominio. Nunca recurre al
// mock. Tras `dispose` ninguna petición sale ni resuelve y el socket se cierra (cierre de sesión o
// cambio de cuenta). Nunca se registra el contenido de un mensaje.
import type {
  ChatMessage,
  ChatPerson,
  ConversationDetail as ApiDetail,
  ConversationPage as ApiConversationPage,
  ConversationSummary as ApiSummary,
  ConversationsSummary as ApiConversationsSummary,
  MarkReadRequest,
  MessagePage as ApiMessagePage,
  MessageReceipt as ApiReceipt,
  ReadState as ApiReadState,
  SendMessageRequest,
} from './chatContract';
import type { PublicProfile } from '@/domain';
import type {
  ChatMessage as DomainMessage,
  ConversationDetail,
  ConversationSummary,
  MessagePage,
  MessageReceipt,
  ReadState,
} from '@/domain/chat';
import { ScopeDisposedError } from '@/domain/profile';

import { createChatRealtime, type ChatRealtimeDeps } from '../realtime/chatRealtime';
import type { ChatRepository } from '../repositories';
import { translateChatError } from './errors';
import { cardToProfile } from './mappers';
import type { ApiTransport } from './transport';

const enc = encodeURIComponent;

export interface ApiChatRepository extends ChatRepository {
  dispose(): void;
}

export interface ApiChatOptions {
  /** Solo pruebas: sustituye el WebSocket, los temporizadores y el azar del socket. */
  socketOptions?: ChatRealtimeDeps['socketOptions'];
}

const toMessage = (m: ChatMessage): DomainMessage => ({
  id: m.id,
  conversationId: m.conversationId,
  seq: m.seq,
  sentByMe: m.sentByMe,
  body: m.body,
  createdAt: m.createdAt,
  clientMessageId: m.clientMessageId ?? null,
});

export const toChatMessage = toMessage;

/** La otra persona del chat → perfil público mínimo (nombre de pila, edad, foto principal). */
function toProfile(
  id: string,
  person: ChatPerson,
  absoluteUrl: (path: string) => string,
): PublicProfile {
  return cardToProfile(
    id,
    { firstName: person.firstName, age: person.age, city: null, photo: person.photo },
    absoluteUrl,
  );
}

export function createApiChatRepository(
  transport: ApiTransport,
  options: ApiChatOptions = {},
): ApiChatRepository {
  const controller = new AbortController();
  const live = () => {
    if (controller.signal.aborted) throw new ScopeDisposedError();
  };
  const url = (path: string) => transport.absoluteUrl(path);
  const realtime = createChatRealtime({
    httpUrl: transport.absoluteUrl('/chat/socket'),
    getToken: async (opts) =>
      transport.freshAccessToken ? transport.freshAccessToken(opts) : null,
    ...(options.socketOptions ? { socketOptions: options.socketOptions } : {}),
  });

  const guard = async <T>(work: () => Promise<T>): Promise<T> => {
    live();
    let result: T;
    try {
      result = await work();
    } catch (error) {
      if (controller.signal.aborted) throw new ScopeDisposedError();
      throw translateChatError(error);
    }
    if (controller.signal.aborted) throw new ScopeDisposedError();
    return result;
  };
  const conv = (id: string) => `/conversations/${enc(id)}`;

  const toSummary = (c: ApiSummary): ConversationSummary => ({
    id: c.id,
    profile: toProfile(c.id, c.person, url),
    lastMessage: c.lastMessage
      ? {
          preview: c.lastMessage.preview,
          sentByMe: c.lastMessage.sentByMe,
          createdAt: c.lastMessage.createdAt,
          seq: c.lastMessage.seq,
        }
      : null,
    unreadCount: c.unreadCount,
    lastActivityAt: c.lastActivityAt,
  });

  return {
    realtime,
    listConversations: (cursor) =>
      guard(async () => {
        const qs = cursor ? `?cursor=${enc(cursor)}` : '';
        const page = await transport.request<ApiConversationPage>({
          method: 'GET',
          path: `/conversations${qs}`,
        });
        return { items: page.items.map(toSummary), nextCursor: page.nextCursor };
      }),
    getSummary: () =>
      guard(async () => {
        const s = await transport.request<ApiConversationsSummary>({
          method: 'GET',
          path: '/conversations/summary',
        });
        return { unreadConversations: s.unreadConversations, unreadMessages: s.unreadMessages };
      }),
    getConversation: (id) =>
      guard(async (): Promise<ConversationDetail> => {
        const d = await transport.request<ApiDetail>({ method: 'GET', path: conv(id) });
        return {
          id: d.id,
          profile: toProfile(d.id, d.person, url),
          createdAt: d.createdAt,
          lastSeq: d.lastSeq,
          myReadSeq: d.myReadSeq,
          otherReadSeq: d.otherReadSeq,
          unreadCount: d.unreadCount,
        };
      }),
    listMessages: (id, query = {}) =>
      guard(async (): Promise<MessagePage> => {
        const params: string[] = [];
        if (query.before !== undefined) params.push(`before=${query.before}`);
        if (query.after !== undefined) params.push(`after=${query.after}`);
        if (query.limit !== undefined) params.push(`limit=${query.limit}`);
        const page = await transport.request<ApiMessagePage>({
          method: 'GET',
          path: `${conv(id)}/messages${params.length ? `?${params.join('&')}` : ''}`,
        });
        return { items: page.items.map(toMessage), hasMore: page.hasMore };
      }),
    sendMessage: (id, clientMessageId, body) =>
      guard(async (): Promise<MessageReceipt> => {
        const request: SendMessageRequest = { clientMessageId, body };
        const r = await transport.request<ApiReceipt>({
          method: 'POST',
          path: `${conv(id)}/messages`,
          body: request,
        });
        return { message: toMessage(r.message), replayed: r.replayed };
      }),
    markRead: (id, upToSeq) =>
      guard(async (): Promise<ReadState> => {
        const request: MarkReadRequest = { upToSeq };
        const r = await transport.request<ApiReadState>({
          method: 'POST',
          path: `${conv(id)}/read`,
          body: request,
        });
        return { myReadSeq: r.myReadSeq, unreadCount: r.unreadCount };
      }),
    dispose() {
      controller.abort();
      realtime.dispose();
    },
  };
}
