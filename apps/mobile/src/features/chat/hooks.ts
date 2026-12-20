import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
  type QueryClient,
} from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { AppState, Platform } from 'react-native';

import { useRepositories } from '@/data/DataSourceProvider';
import type { ChatRealtimeEvent } from '@/data/realtime/chatRealtime';
import type { ChatSocketState } from '@/data/realtime/chatSocket';
import type { ChatRepository } from '@/data/repositories';
import { AuthError } from '@/domain/auth/types';
import {
  ChatError,
  mergeMessages,
  type ChatMessage,
  type ConversationDetail,
  type ConversationPage,
  type ConversationsSummary,
  type MessageQuery,
  type PendingMessage,
} from '@/domain/chat';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { SAFETY_STATUS_KEY } from '@/features/safety/hooks';
import { newUuid } from '@/lib/uuid';

import {
  CHAT_DETAIL_ROOT,
  CHAT_LIST_KEY,
  CHAT_MESSAGES_ROOT,
  CHAT_SUMMARY_KEY,
  chatDetailKey,
  chatMessagesKey,
} from './keys';
import { dropConversation, refreshLists } from './cache';
import { getOutbox, type Outbox } from './outbox';

export { dropConversation };

export * from './keys';

/** Mensajes por página y recuperación. */
export const PAGE_SIZE = 30;
const RECOVER_LIMIT = 100;
/** Refresco suave de lo abierto mientras el socket no está disponible. */
export const SOFT_REFETCH_MS = 15_000;
const SUMMARY_POLL_MS = 60_000;

/** Repositorio del chat (solo cuentas); `undefined` en la demo. */
export function useChatRepository(): ChatRepository | undefined {
  return useRepositories().chat;
}

/** Historial en caché: `items` ascendentes por `seq`; `hasMore` = quedan mensajes anteriores. */
export interface MessagesCache {
  items: ChatMessage[];
  hasMore: boolean;
}

// --- primer plano ---------------------------------------------------------------------------------

function isForeground(): boolean {
  if (Platform.OS === 'web') {
    return typeof document === 'undefined' || document.visibilityState !== 'hidden';
  }
  // `unknown` (arranque) cuenta como primer plano: solo `background`/`inactive` pausan el socket.
  return AppState.currentState !== 'background' && AppState.currentState !== 'inactive';
}

/** `true` con la app en primer plano (AppState en nativo, `visibilityState` en web). */
export function useAppActive(): boolean {
  const [active, setActive] = useState(isForeground);
  useEffect(() => {
    if (Platform.OS === 'web' && typeof document !== 'undefined') {
      const onChange = () => setActive(isForeground());
      document.addEventListener('visibilitychange', onChange);
      return () => document.removeEventListener('visibilitychange', onChange);
    }
    const sub = AppState.addEventListener('change', (state) =>
      setActive(state !== 'background' && state !== 'inactive'),
    );
    return () => sub.remove();
  }, []);
  return active;
}

// --- estado del socket ----------------------------------------------------------------------------

function useSocketState(repo: ChatRepository | undefined): ChatSocketState {
  return useSyncExternalStore(
    (notify) =>
      repo
        ? repo.realtime.subscribe((event) => {
            if (event.kind === 'state') notify();
          })
        : () => undefined,
    () => (repo ? repo.realtime.getState() : 'stopped'),
    () => 'stopped',
  );
}

/** El socket está caído (sin contar «sin uso»): la app sigue por HTTP con refresco suave. */
export function useRealtimeDown(repo: ChatRepository | undefined): boolean {
  const state = useSocketState(repo);
  return !!repo && state !== 'open' && state !== 'stopped';
}

/** `true` solo mientras reintenta conectar o se rindió (indicador discreto «Reconectando…»). */
export function useReconnecting(repo: ChatRepository | undefined): boolean {
  const state = useSocketState(repo);
  return !!repo && (state === 'backoff' || state === 'halted');
}

// --- consultas ------------------------------------------------------------------------------------

const keepRetrying = (failures: number, error: unknown) =>
  !(error instanceof ChatError) && !(error instanceof ScopeDisposedError) && failures < 1;

export function useConversationList(enabled = true) {
  const repo = useChatRepository();
  return useInfiniteQuery({
    queryKey: CHAT_LIST_KEY,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }): Promise<ConversationPage> =>
      repo ? repo.listConversations(pageParam) : Promise.reject(new Error('No chat source.')),
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    enabled: enabled && repo !== undefined,
    staleTime: 10_000,
    retry: keepRetrying,
  });
}

/** Contadores para la insignia de «Mensajes». */
export function useChatSummary(enabled = true) {
  const repo = useChatRepository();
  const down = useRealtimeDown(repo);
  return useQuery({
    queryKey: CHAT_SUMMARY_KEY,
    queryFn: (): Promise<ConversationsSummary> =>
      repo ? repo.getSummary() : Promise.reject(new Error('No chat source.')),
    enabled: enabled && repo !== undefined,
    staleTime: 15_000,
    refetchInterval: down ? SUMMARY_POLL_MS : false,
    retry: keepRetrying,
  });
}

export function useConversation(id: string, enabled = true) {
  const repo = useChatRepository();
  const down = useRealtimeDown(repo);
  return useQuery({
    queryKey: chatDetailKey(id),
    queryFn: (): Promise<ConversationDetail> =>
      repo ? repo.getConversation(id) : Promise.reject(new Error('No chat source.')),
    enabled: enabled && repo !== undefined,
    staleTime: 10_000,
    refetchInterval: down ? SOFT_REFETCH_MS : false,
    retry: keepRetrying,
  });
}

/** Recupera lo posterior al último `seq` conocido (pagina mientras haya más). */
async function recover(repo: ChatRepository, id: string, known: MessagesCache) {
  let items = known.items;
  for (let guard = 0; guard < 50; guard += 1) {
    const last = items[items.length - 1];
    const page = await repo.listMessages(id, { after: last?.seq ?? 0, limit: RECOVER_LIMIT });
    items = mergeMessages(items, page.items);
    if (!page.hasMore || page.items.length === 0) break;
  }
  return { items, hasMore: known.hasMore };
}

/**
 * Historial de una conversación. La primera carga trae los últimos mensajes; cualquier recarga
 * posterior (foco, reconexión, refresco suave) recupera solo `after=<último seq>` y NUNCA sustituye
 * lo ya visto.
 */
export function useMessages(id: string, enabled = true) {
  const repo = useChatRepository();
  const down = useRealtimeDown(repo);
  return useQuery({
    queryKey: chatMessagesKey(id),
    queryFn: async ({ client }): Promise<MessagesCache> => {
      if (!repo) throw new Error('No chat source.');
      const known = client.getQueryData<MessagesCache>(chatMessagesKey(id));
      if (known && known.items.length > 0) return recover(repo, id, known);
      const page = await repo.listMessages(id, { limit: PAGE_SIZE });
      return { items: page.items, hasMore: page.hasMore };
    },
    enabled: enabled && repo !== undefined,
    staleTime: 5_000,
    refetchInterval: down ? SOFT_REFETCH_MS : false,
    retry: keepRetrying,
  });
}

/** Carga los mensajes anteriores (`before=<primer seq>`) y los antepone. */
export function useLoadOlder(id: string) {
  const repo = useChatRepository();
  const qc = useQueryClient();
  const [loading, setLoading] = useState(false);
  const busy = useRef(false);
  const load = useCallback(async () => {
    const cache = qc.getQueryData<MessagesCache>(chatMessagesKey(id));
    const first = cache?.items[0];
    if (!repo || !cache || !cache.hasMore || !first || busy.current) return;
    busy.current = true;
    setLoading(true);
    try {
      const query: MessageQuery = { before: first.seq, limit: PAGE_SIZE };
      const page = await repo.listMessages(id, query);
      qc.setQueryData<MessagesCache>(chatMessagesKey(id), (old) =>
        old ? { items: mergeMessages(old.items, page.items), hasMore: page.hasMore } : old,
      );
    } catch {
      // Se puede volver a intentar al subir otra vez.
    } finally {
      busy.current = false;
      setLoading(false);
    }
  }, [repo, qc, id]);
  return { loadOlder: load, loadingOlder: loading };
}

// --- caché ----------------------------------------------------------------------------------------

/**
 * Fusiona mensajes llegados fuera de una página (socket, recibo de envío) SOLO si son contiguos a
 * lo cargado: un hueco (p. ej. mensajes perdidos mientras no había conexión) nunca se tapa, porque
 * la recuperación pide `after=<último seq>` y marcar leído usa el último mostrado (D-01). Con hueco o
 * sin caché (primera carga en vuelo, D-07) se vuelve a consultar desde lo contiguo.
 */
export function mergeIntoMessages(qc: QueryClient, id: string, incoming: ChatMessage[]): void {
  let gap = false;
  qc.setQueryData<MessagesCache>(chatMessagesKey(id), (old) => {
    if (!old) {
      gap = true;
      return old;
    }
    let top = old.items.length > 0 ? old.items[old.items.length - 1]!.seq : 0;
    const accepted: ChatMessage[] = [];
    for (const m of [...incoming].sort((a, b) => a.seq - b.seq)) {
      if (m.seq <= top) accepted.push(m);
      else if (m.seq === top + 1) {
        accepted.push(m);
        top = m.seq;
      } else {
        gap = true;
        break;
      }
    }
    return accepted.length > 0 ? { ...old, items: mergeMessages(old.items, accepted) } : old;
  });
  if (gap) void qc.invalidateQueries({ queryKey: chatMessagesKey(id), exact: true });
  const top = Math.max(...incoming.map((m) => m.seq));
  qc.setQueryData<ConversationDetail>(chatDetailKey(id), (d) =>
    d && top > d.lastSeq ? { ...d, lastSeq: top } : d,
  );
}

function patchListUnread(qc: QueryClient, id: string, unreadCount: number): void {
  qc.setQueryData<InfiniteData<ConversationPage>>(CHAT_LIST_KEY, (data) =>
    data
      ? {
          ...data,
          pages: data.pages.map((p) => ({
            ...p,
            items: p.items.map((c) => (c.id === id ? { ...c, unreadCount } : c)),
          })),
        }
      : data,
  );
}

// --- tiempo real → caché --------------------------------------------------------------------------

/** Aplica un evento del socket a la caché. Todo es idempotente (duplicados y desorden son inocuos). */
export function applyRealtimeEvent(qc: QueryClient, event: ChatRealtimeEvent): void {
  if (event.kind === 'ready') {
    // Tras cada (re)conexión: recuperar `after=<último seq>` de lo cargado y recargar lista y contadores.
    void qc.invalidateQueries({ queryKey: CHAT_MESSAGES_ROOT });
    void qc.invalidateQueries({ queryKey: CHAT_DETAIL_ROOT });
    refreshLists(qc);
    return;
  }
  if (event.kind === 'state') {
    // 4403: cambió el estado de seguridad (suspensión, restricción): se vuelve a consultar.
    if (event.state === 'halted' && event.reason === 'forbidden') {
      void qc.invalidateQueries({ queryKey: SAFETY_STATUS_KEY });
    }
    return;
  }
  const frame = event.frame;
  switch (frame.type) {
    case 'message.created': {
      mergeIntoMessages(qc, frame.conversationId, [frame.message]);
      refreshLists(qc);
      return;
    }
    case 'conversation.read': {
      const id = frame.conversationId;
      if (frame.reader === 'other') {
        qc.setQueryData<ConversationDetail>(chatDetailKey(id), (d) =>
          d ? { ...d, otherReadSeq: Math.max(d.otherReadSeq, frame.upToSeq) } : d,
        );
      } else {
        qc.setQueryData<ConversationDetail>(chatDetailKey(id), (d) =>
          d
            ? {
                ...d,
                myReadSeq: Math.max(d.myReadSeq, frame.upToSeq),
                unreadCount: frame.unreadCount ?? d.unreadCount,
              }
            : d,
        );
        if (typeof frame.unreadCount === 'number') patchListUnread(qc, id, frame.unreadCount);
        void qc.invalidateQueries({ queryKey: CHAT_SUMMARY_KEY });
      }
      return;
    }
    case 'conversation.changed': {
      const id = frame.conversationId;
      refreshLists(qc);
      void qc.invalidateQueries({ queryKey: chatDetailKey(id) });
      void qc.invalidateQueries({ queryKey: chatMessagesKey(id) });
      return;
    }
    default:
      return;
  }
}

const bridges = new WeakMap<ChatRepository, { users: number; off: () => void }>();

/**
 * Mantiene el socket abierto mientras haya alguna pantalla del chat (o las pestañas de quien busca
 * pareja) y vuelca sus eventos en la caché. Varias pantallas comparten un único suscriptor y un
 * único socket. Se pausa en segundo plano y se cierra al cambiar de cuenta o cerrar sesión
 * (`dispose` del repositorio).
 */
export function useChatRealtime(enabled = true): void {
  const repo = useChatRepository();
  const qc = useQueryClient();
  const active = useAppActive();
  useEffect(() => {
    if (!repo || !enabled) return;
    let entry = bridges.get(repo);
    if (!entry) {
      entry = { users: 0, off: repo.realtime.subscribe((event) => applyRealtimeEvent(qc, event)) };
      bridges.set(repo, entry);
    }
    entry.users += 1;
    const release = repo.realtime.acquire();
    return () => {
      release();
      const current = bridges.get(repo);
      if (!current) return;
      current.users -= 1;
      if (current.users <= 0) {
        current.off();
        bridges.delete(repo);
      }
    };
  }, [repo, qc, enabled]);
  useEffect(() => {
    if (repo && enabled) repo.realtime.setForeground(active);
  }, [repo, enabled, active]);
}

/** Nº de conversaciones con mensajes sin leer, para la insignia de la pestaña. */
export function useUnreadBadge(enabled = true): number {
  const summary = useChatSummary(enabled);
  return summary.data?.unreadConversations ?? 0;
}

// --- envío ----------------------------------------------------------------------------------------

function failureOf(error: unknown): PendingMessage['failure'] {
  if (error instanceof ChatError) return error.code;
  if (error instanceof ConnectionError) return 'network';
  if (error instanceof AuthError && error.failure.kind === 'api' && error.failure.status === 403) {
    return 'restricted';
  }
  return 'unknown';
}

async function attempt(
  repo: ChatRepository,
  qc: QueryClient,
  outbox: Outbox,
  pending: PendingMessage,
): Promise<void> {
  outbox.update(pending.clientMessageId, { status: 'sending', failure: null });
  try {
    const receipt = await repo.sendMessage(
      pending.conversationId,
      pending.clientMessageId,
      pending.body,
    );
    mergeIntoMessages(qc, pending.conversationId, [receipt.message]);
    outbox.remove(pending.clientMessageId);
    refreshLists(qc);
  } catch (error) {
    if (error instanceof ScopeDisposedError) {
      outbox.remove(pending.clientMessageId);
      return;
    }
    const failure = failureOf(error);
    outbox.update(pending.clientMessageId, { status: 'failed', failure });
    if (failure === 'conversation_unavailable' || failure === 'conversation_not_found') {
      // Bloqueo, fin del match o restricción: la pantalla lo detecta al volver a consultar.
      void qc.invalidateQueries({ queryKey: chatDetailKey(pending.conversationId) });
      void qc.invalidateQueries({ queryKey: CHAT_LIST_KEY });
    }
  }
}

/** Envía en orden por conversación (cadena de promesas): el servidor asigna `seq` en ese orden. */
function dispatch(repo: ChatRepository, qc: QueryClient, pending: PendingMessage): void {
  const outbox = getOutbox(repo);
  const chain = outbox.chains.get(pending.conversationId) ?? Promise.resolve();
  const next = chain.then(() => {
    const current = outbox.get(pending.clientMessageId);
    return current ? attempt(repo, qc, outbox, current) : undefined;
  });
  outbox.chains.set(pending.conversationId, next);
}

export function useSendMessage(conversationId: string) {
  const repo = useChatRepository();
  const qc = useQueryClient();
  const send = useCallback(
    (body: string): string | null => {
      if (!repo) return null;
      const pending: PendingMessage = {
        // Una sola vez por mensaje: los reintentos repiten este id.
        clientMessageId: newUuid(),
        conversationId,
        body,
        createdAt: new Date().toISOString(),
        status: 'sending',
        failure: null,
      };
      getOutbox(repo).put(pending);
      dispatch(repo, qc, pending);
      return pending.clientMessageId;
    },
    [repo, qc, conversationId],
  );
  const retry = useCallback(
    (clientMessageId: string) => {
      if (!repo) return;
      const pending = getOutbox(repo).get(clientMessageId);
      if (pending && pending.status === 'failed') dispatch(repo, qc, pending);
    },
    [repo, qc],
  );
  const discard = useCallback(
    (clientMessageId: string) => {
      if (repo) getOutbox(repo).remove(clientMessageId);
    },
    [repo],
  );
  return { send, retry, discard };
}

// --- lectura --------------------------------------------------------------------------------------

/**
 * Marca como leído hasta `upToSeq`: solo si la pantalla está enfocada, la app en primer plano y el
 * final de la lista visible (`canRead`), y solo si sube sobre lo ya enviado o lo ya leído (sin
 * escrituras repetidas).
 */
export function useMarkRead(
  conversationId: string,
  upToSeq: number,
  canRead: boolean,
  /** Lo ya leído según el servidor (`undefined` mientras no se conoce). */
  myRead: number | undefined,
) {
  const repo = useChatRepository();
  const qc = useQueryClient();
  const sent = useRef(0);
  const mutation = useMutation({
    mutationFn: (seq: number) =>
      repo ? repo.markRead(conversationId, seq) : Promise.reject(new Error('No chat source.')),
    onSuccess: (state) => {
      qc.setQueryData<ConversationDetail>(chatDetailKey(conversationId), (d) =>
        d ? { ...d, myReadSeq: state.myReadSeq, unreadCount: state.unreadCount } : d,
      );
      patchListUnread(qc, conversationId, state.unreadCount);
      void qc.invalidateQueries({ queryKey: CHAT_SUMMARY_KEY });
    },
  });
  const { mutate } = mutation;
  useEffect(() => {
    if (!canRead || myRead === undefined || upToSeq <= 0) return;
    if (upToSeq <= myRead || upToSeq <= sent.current) return;
    const previous = sent.current;
    sent.current = upToSeq;
    mutate(upToSeq, {
      onError: () => {
        // Se podrá reintentar con el siguiente cambio (nunca se marca nada que no se registró).
        if (sent.current === upToSeq) sent.current = previous;
      },
    });
  }, [canRead, myRead, upToSeq, mutate]);
}
