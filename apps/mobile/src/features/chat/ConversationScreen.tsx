import { useRouter } from 'expo-router';
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  FlatList,
  Pressable,
  StyleSheet,
  View,
  type NativeScrollEvent,
  type NativeSyntheticEvent,
} from 'react-native';

import {
  AppText,
  Button,
  EmptyState,
  ErrorState,
  IconButton,
  LoadingState,
  ProfilePhoto,
  Screen,
} from '@/components';
import { colors, MIN_TOUCH, radii, shadows, spacing } from '@/design';
import { ChatError, type ChatMessage, type PendingMessage } from '@/domain/chat';
import { conversationTarget, messageTarget } from '@/domain/safety';
import { SafetyMenu, type SafetyMenuHandle } from '@/features/safety/SafetyMenu';

import { Composer } from './Composer';
import { dropConversation } from './cache';
import {
  useAppActive,
  useChatRealtime,
  useChatRepository,
  useConversation,
  useLoadOlder,
  useMarkRead,
  useMessages,
  PAGE_SIZE,
  useReconnecting,
  useSendMessage,
} from './hooks';
import { MessageBubble } from './MessageBubble';
import { usePending } from './outbox';
import { dayKey, dayLabel } from './time';
import { useKeyboardInset } from './useKeyboardInset';
import { useQueryClient } from '@tanstack/react-query';

/** A esta distancia (px) del final se considera «al final» (se pega al final y se marca leído). */
const BOTTOM_SLACK = 48;
/** A esta distancia (px) del principio se piden los mensajes anteriores. */
const TOP_TRIGGER = 80;

type Row =
  | { kind: 'day'; key: string; label: string }
  | {
      kind: 'message';
      key: string;
      message: ChatMessage | PendingMessage;
      pending: PendingMessage | null;
    };

const isPending = (m: ChatMessage | PendingMessage): m is PendingMessage => 'status' in m;

const FAILURE_TEXT: Record<string, string> = {
  rate_limited: 'Vas muy deprisa. Espera un momento y reintenta.',
  message_too_long: 'El mensaje es demasiado largo.',
  message_empty: 'El mensaje está vacío.',
  restricted: 'Esta función no está disponible ahora mismo en tu cuenta.',
  network: 'Sin conexión con el servidor.',
};

/** Filas del historial: separadores de día + mensajes (servidor + pendientes aún sin confirmar). */
export function buildRows(
  server: readonly ChatMessage[],
  pending: readonly PendingMessage[],
  now: Date = new Date(),
): Row[] {
  const confirmed = new Set(server.map((m) => m.clientMessageId).filter(Boolean));
  const open = pending.filter((p) => !confirmed.has(p.clientMessageId));
  const all: (ChatMessage | PendingMessage)[] = [...server, ...open];
  const rows: Row[] = [];
  let lastDay = '';
  for (const message of all) {
    const day = dayKey(message.createdAt);
    if (day !== lastDay) {
      lastDay = day;
      rows.push({ kind: 'day', key: `day-${day}`, label: dayLabel(message.createdAt, now) });
    }
    const p = isPending(message) ? message : null;
    rows.push({
      kind: 'message',
      key: p ? `p-${p.clientMessageId}` : (message as ChatMessage).id,
      message,
      pending: p,
    });
  }
  return rows;
}

interface MessageRowProps {
  message: ChatMessage | PendingMessage;
  senderName: string;
  mine: boolean;
  statusText: string | null;
  statusFailed: boolean;
  onRetry: (clientMessageId: string) => void;
  onDiscard: (clientMessageId: string) => void;
  onReport: (messageId: string) => void;
}

/** Una fila memorizada: un mensaje nuevo no vuelve a pintar las demás. */
const MessageRow = memo(function MessageRow({
  message,
  senderName,
  mine,
  statusText,
  statusFailed,
  onRetry,
  onDiscard,
  onReport,
}: MessageRowProps) {
  const p = isPending(message) ? message : null;
  const id = p ? p.clientMessageId : (message as ChatMessage).id;
  const failure = p?.status === 'failed' && p.failure ? FAILURE_TEXT[p.failure] : null;
  return (
    <View style={mine ? styles.endRow : styles.startRow}>
      <MessageBubble
        id={id}
        body={message.body}
        createdAt={message.createdAt}
        mine={mine}
        senderName={senderName}
        status={statusText === null ? null : { text: statusText, failed: statusFailed }}
        onRetry={p ? () => onRetry(p.clientMessageId) : undefined}
        onDiscard={p ? () => onDiscard(p.clientMessageId) : undefined}
        onReport={!p && !mine ? () => onReport(id) : undefined}
      />
      {failure ? (
        <AppText variant="caption" tone="muted" style={styles.failure}>
          {failure}
        </AppText>
      ) : null}
    </View>
  );
});

/**
 * Conversación (`/chat/[id]`): historial persistente, mensajes en tiempo real, envío idempotente con
 * reintento, lectura solo cuando se ve, y denuncia/bloqueo con la seguridad de la Fase 8. Texto
 * siempre plano. Si el servidor deja de autorizar la conversación (bloqueo, fin del match,
 * restricción) se muestra «ya no está disponible» sin motivos.
 */
export function ConversationScreen({ id, focused = true }: { id: string; focused?: boolean }) {
  const router = useRouter();
  const qc = useQueryClient();
  const repo = useChatRepository();
  const appActive = useAppActive();
  useChatRealtime(repo !== undefined);
  const reconnecting = useReconnecting(repo);
  const keyboardInset = useKeyboardInset();

  // Una vez que el servidor dice «no disponible» / «no encontrada» no se vuelve a consultar.
  const [gone, setGone] = useState<'conversation_unavailable' | 'conversation_not_found' | null>(
    null,
  );
  const detail = useConversation(id, gone === null);
  const messages = useMessages(id, gone === null);
  const pending = usePending(repo, id);
  const { loadOlder, loadingOlder } = useLoadOlder(id);
  const { send, retry, discard } = useSendMessage(id);
  const menuRef = useRef<SafetyMenuHandle>(null);

  const server = useMemo(() => messages.data?.items ?? [], [messages.data]);
  const hasMore = messages.data?.hasMore ?? false;
  const rows = useMemo(() => buildRows(server, pending), [server, pending]);

  const error = detail.error ?? messages.error;
  const code = error instanceof ChatError ? error.code : null;
  if (gone === null && (code === 'conversation_unavailable' || code === 'conversation_not_found')) {
    setGone(code);
  }
  const unavailable = gone === 'conversation_unavailable';
  const notFound = gone === 'conversation_not_found';
  useEffect(() => {
    // Bloqueo, fin del match o restricción: se retira de las cachés todo lo de esta conversación.
    if (gone !== null) dropConversation(qc, id);
  }, [gone, qc, id]);

  // --- scroll ------------------------------------------------------------------------------------
  // Lista invertida (virtualizada): el desplazamiento 0 es el final de la conversación y los
  // mensajes anteriores se añaden al otro extremo sin mover lo que se está leyendo.
  const list = useRef<FlatList<Row>>(null);
  const stick = useRef(true);
  const [atBottom, setAtBottom] = useState(true);
  const [showNew, setShowNew] = useState(false);
  const reversed = useMemo(() => [...rows].reverse(), [rows]);

  const scrollEnd = useCallback((animated = false) => {
    list.current?.scrollToOffset({ offset: 0, animated });
  }, []);

  const onScroll = (event: NativeSyntheticEvent<NativeScrollEvent>) => {
    const { contentOffset, contentSize, layoutMeasurement } = event.nativeEvent;
    const bottom = contentOffset.y <= BOTTOM_SLACK;
    stick.current = bottom;
    setAtBottom(bottom);
    if (bottom) setShowNew(false);
    const toTop = contentSize.height - layoutMeasurement.height - contentOffset.y;
    if (toTop <= TOP_TRIGGER && hasMore && !loadingOlder) void loadOlder();
  };

  const lastSeq = server.length > 0 ? server[server.length - 1]!.seq : 0;
  const [seenSeq, setSeenSeq] = useState(lastSeq);
  if (lastSeq !== seenSeq) {
    setSeenSeq(lastSeq);
    if (!atBottom && seenSeq > 0 && lastSeq > seenSeq) setShowNew(true);
  }
  useEffect(() => {
    if (stick.current) scrollEnd(false);
  }, [rows.length, scrollEnd]);

  const jumpToNew = () => {
    stick.current = true;
    setShowNew(false);
    setAtBottom(true);
    scrollEnd(true);
  };

  // --- lectura ----------------------------------------------------------------------------------
  useMarkRead(
    id,
    lastSeq,
    gone === null && focused && appActive && atBottom && messages.isSuccess,
    detail.data?.myReadSeq,
  );

  // --- envío ------------------------------------------------------------------------------------
  const onSend = (text: string) => {
    stick.current = true;
    setShowNew(false);
    setAtBottom(true);
    send(text);
    scrollEnd(false);
  };

  const person = detail.data?.profile ?? null;
  const name = person?.displayName ?? '';
  const otherReadSeq = detail.data?.otherReadSeq ?? 0;
  const lastOwnKey = (() => {
    for (let i = rows.length - 1; i >= 0; i -= 1) {
      const row = rows[i]!;
      if (row.kind === 'message' && (row.pending !== null || (row.message as ChatMessage).sentByMe))
        return row.key;
    }
    return null;
  })();

  const report = useCallback(
    (messageId: string) => menuRef.current?.open([messageTarget(messageId, id, name)]),
    [id, name],
  );

  const renderRow = ({ item: row }: { item: Row }) => {
    if (row.kind === 'day') {
      return (
        <AppText variant="caption" tone="muted" style={styles.day} accessibilityRole="header">
          {row.label}
        </AppText>
      );
    }
    const { message, pending: p } = row;
    const mine = p !== null || (message as ChatMessage).sentByMe;
    let statusText: string | null = null;
    if (p?.status === 'failed') statusText = 'No se ha enviado · Reintentar';
    else if (p) statusText = 'Enviando…';
    else if (mine && row.key === lastOwnKey) {
      statusText = (message as ChatMessage).seq <= otherReadSeq ? 'Leído' : 'Enviado';
    }
    return (
      <MessageRow
        message={message}
        senderName={name}
        mine={mine}
        statusText={statusText}
        statusFailed={p?.status === 'failed'}
        onRetry={retry}
        onDiscard={discard}
        onReport={report}
      />
    );
  };

  const back = () => (router.canGoBack() ? router.back() : router.replace('/messages'));

  let body;
  let footer: React.ReactNode;
  if (!repo) {
    body = <EmptyState title="Los mensajes son de las cuentas" />;
  } else if (unavailable || notFound) {
    body = (
      <EmptyState
        title={
          unavailable
            ? 'Esta conversación ya no está disponible'
            : 'No encontramos esta conversación'
        }
        actionLabel="Ver mis mensajes"
        onAction={() => router.replace('/messages')}
      />
    );
  } else if (messages.isPending || detail.isPending) {
    body = <LoadingState label="Cargando la conversación…" />;
  } else if (messages.isError || detail.isError || !person) {
    body = (
      <ErrorState
        message="No hemos podido cargar la conversación."
        onRetry={() => {
          void messages.refetch();
          void detail.refetch();
        }}
      />
    );
  } else {
    footer = <Composer onSend={onSend} />;
    body = (
      <View style={styles.flex}>
        {rows.length === 0 && !hasMore ? (
          <View style={[styles.flex, styles.empty]} testID="chat-history">
            <AppText tone="muted" style={styles.center} testID="chat-empty">
              Aún no hay mensajes. Escribe el primero.
            </AppText>
          </View>
        ) : (
          <FlatList
            ref={list}
            inverted
            data={reversed}
            keyExtractor={(row) => row.key}
            renderItem={renderRow}
            style={styles.flex}
            contentContainerStyle={styles.history}
            onScroll={onScroll}
            scrollEventThrottle={16}
            initialNumToRender={PAGE_SIZE}
            // Con mensajes nuevos se conserva lo que se está leyendo; al final, se sigue.
            maintainVisibleContentPosition={{
              minIndexForVisible: 0,
              autoscrollToTopThreshold: BOTTOM_SLACK,
            }}
            // En una lista invertida el pie queda arriba del todo.
            ListFooterComponent={
              hasMore ? (
                <Button
                  label="Ver mensajes anteriores"
                  variant="ghost"
                  loading={loadingOlder}
                  onPress={() => void loadOlder()}
                  testID="chat-load-older"
                />
              ) : undefined
            }
            keyboardShouldPersistTaps="handled"
            showsVerticalScrollIndicator={false}
            testID="chat-history"
          />
        )}
        {showNew ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Mensajes nuevos. Ir al final"
            onPress={jumpToNew}
            style={styles.newPill}
            testID="chat-new-messages"
          >
            <AppText variant="label" tone="onPrimary">
              Mensajes nuevos ↓
            </AppText>
          </Pressable>
        ) : null}
      </View>
    );
  }

  const header = (
    <View style={styles.header}>
      <View style={styles.headerRow}>
        <IconButton icon="chevron-back" label="Atrás" size="sm" onPress={back} testID="chat-back" />
        {person ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Ver el perfil de ${name}`}
            onPress={() => router.push(`/connections/${id}`)}
            style={styles.who}
            testID="chat-header-profile"
          >
            <ProfilePhoto profile={person} crop="head" radius={radii.pill} style={styles.avatar} />
            <AppText
              variant="title"
              numberOfLines={1}
              style={styles.flex}
              accessibilityRole="header"
            >
              {name}, {person.age}
            </AppText>
          </Pressable>
        ) : (
          <View style={styles.who} />
        )}
        {person && !unavailable && !notFound ? (
          <>
            <SafetyMenu
              targets={[conversationTarget(id, name)]}
              label="Más opciones de la conversación"
              testID="chat-safety-menu"
              onFinished={() => router.replace('/messages')}
            />
            <SafetyMenu
              menuRef={menuRef}
              hideTrigger
              targets={[]}
              reportLabel="Denunciar este mensaje"
              onFinished={() => router.replace('/messages')}
            />
          </>
        ) : null}
      </View>
      {reconnecting ? (
        <AppText variant="caption" tone="muted" testID="chat-reconnecting">
          Reconectando…
        </AppText>
      ) : null}
    </View>
  );

  const screen = (
    <Screen
      scroll={false}
      padded={false}
      header={header}
      footer={footer}
      contentStyle={styles.flex}
      testID="conversation-screen"
    >
      {body}
    </Screen>
  );

  // Teclado: iOS nativo con KeyboardAvoidingView; web (Safari) con el `visualViewport`; Android
  // redimensiona la ventana por sí solo.
  if (Platform.OS === 'ios') {
    return (
      <KeyboardAvoidingView behavior="padding" style={styles.flex} testID="chat-keyboard">
        {screen}
      </KeyboardAvoidingView>
    );
  }
  return (
    <View style={[styles.flex, { paddingBottom: keyboardInset }]} testID="chat-keyboard">
      {screen}
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  header: { gap: spacing.xs },
  headerRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  who: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    minHeight: MIN_TOUCH,
  },
  avatar: { width: spacing.huge, height: spacing.huge },
  history: { padding: spacing.lg, gap: spacing.sm, flexGrow: 1, justifyContent: 'flex-start' },
  empty: { padding: spacing.lg, justifyContent: 'flex-end' },
  center: { textAlign: 'center' },
  day: { alignSelf: 'center', marginVertical: spacing.sm },
  endRow: { alignItems: 'flex-end' },
  startRow: { alignItems: 'flex-start' },
  failure: { maxWidth: '82%', textAlign: 'right' },
  newPill: {
    position: 'absolute',
    bottom: spacing.md,
    alignSelf: 'center',
    minHeight: MIN_TOUCH,
    justifyContent: 'center',
    paddingHorizontal: spacing.lg,
    borderRadius: radii.pill,
    backgroundColor: colors.primary,
    ...shadows.floating,
  },
});
