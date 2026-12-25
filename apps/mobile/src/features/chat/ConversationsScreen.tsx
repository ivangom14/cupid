import { useRouter } from 'expo-router';
import { useEffect, useRef } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  ProfilePhoto,
  Screen,
  ScreenHeader,
} from '@/components';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import { ChatError, type ConversationSummary } from '@/domain/chat';
import { CAPABILITY_RESTRICTED_NOTICE } from '@/domain/safety';
import { PushPrompt } from '@/features/notifications/PushPrompt';
import { useSafetyStatus } from '@/features/safety/hooks';

import { useChatRepository, useConversationList } from './hooks';
import { listTime } from './time';

/** Texto de la vista previa: «Tú: …» si el último mensaje es propio. */
export function previewText(c: ConversationSummary): string {
  if (!c.lastMessage) return 'Aún no hay mensajes. ¡Rompe el hielo!';
  return `${c.lastMessage.sentByMe ? 'Tú: ' : ''}${c.lastMessage.preview}`;
}

function Row({
  conversation,
  onOpen,
  now,
}: {
  conversation: ConversationSummary;
  onOpen: () => void;
  now: Date;
}) {
  const { profile, unreadCount, lastMessage } = conversation;
  const unread = unreadCount > 0;
  const when = listTime(lastMessage?.createdAt ?? conversation.lastActivityAt, now);
  const label = `Conversación con ${profile.displayName}${
    unread ? `, ${unreadCount} ${unreadCount === 1 ? 'mensaje sin leer' : 'mensajes sin leer'}` : ''
  }. ${previewText(conversation)}`;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onOpen}
      style={styles.row}
      testID={`conversation-${conversation.id}`}
    >
      <ProfilePhoto profile={profile} crop="head" radius={radii.pill} style={styles.avatar} />
      <View style={styles.flex}>
        <View style={styles.line}>
          <AppText variant={unread ? 'title' : 'bodyStrong'} numberOfLines={1} style={styles.flex}>
            {profile.displayName}, {profile.age}
          </AppText>
          <AppText variant="caption" tone={unread ? 'primary' : 'subtle'}>
            {when}
          </AppText>
        </View>
        <View style={styles.line}>
          <AppText
            variant={unread ? 'bodyStrong' : 'body'}
            tone={unread ? 'default' : 'muted'}
            numberOfLines={1}
            style={styles.flex}
            testID={`conversation-preview-${conversation.id}`}
          >
            {previewText(conversation)}
          </AppText>
          {unread ? (
            <View style={styles.dot} testID={`conversation-unread-${conversation.id}`}>
              <AppText variant="caption" tone="onPrimary" style={styles.dotText}>
                {unreadCount > 9 ? '9+' : String(unreadCount)}
              </AppText>
            </View>
          ) : null}
        </View>
      </View>
    </Pressable>
  );
}

/**
 * Pestaña «Mensajes»: conversaciones con las personas con las que hay match, ordenadas por actividad.
 * En la demo no existe el chat: estado vacío explicativo, sin datos simulados ni llamadas a la API.
 */
export function ConversationsScreen({ active = true }: { active?: boolean }) {
  const router = useRouter();
  const repo = useChatRepository();
  const query = useConversationList();
  const status = useSafetyStatus();
  const refetch = query.refetch;
  const wasActive = useRef(active);
  useEffect(() => {
    // Al volver a la pestaña se recarga lo obsoleto (el socket solo avisa; la verdad es el servidor).
    if (active && !wasActive.current && repo) void refetch();
    wasActive.current = active;
  }, [active, repo, refetch]);

  const items = query.data?.pages.flatMap((p) => p.items) ?? [];
  const restricted =
    status.data?.restricted.includes('contact') === true ||
    (query.error instanceof Error &&
      !(query.error instanceof ChatError) &&
      isForbidden(query.error));
  const now = new Date();

  let body;
  if (!repo) {
    body = (
      <EmptyState
        title="Los mensajes son de las cuentas"
        message="En el modo demo no hay conversaciones: los mensajes solo existen con una cuenta real y cuando hay un match."
      />
    );
  } else if (restricted) {
    body = (
      <View style={styles.notice} accessibilityRole="alert" testID="chat-restricted">
        <AppText variant="bodyStrong">{CAPABILITY_RESTRICTED_NOTICE}</AppText>
        <AppText variant="caption" tone="muted">
          La conversación se conserva. Puedes consultar tus medidas en el Centro de seguridad.
        </AppText>
        <Button
          label="Ver mis medidas"
          variant="soft"
          onPress={() => router.push('/safety/measures')}
        />
      </View>
    );
  } else if (query.isPending) body = <LoadingState label="Cargando tus conversaciones…" />;
  else if (query.isError) {
    body = (
      <ErrorState
        message="No hemos podido cargar tus conversaciones."
        onRetry={() => void query.refetch()}
      />
    );
  } else if (items.length === 0) {
    body = (
      <EmptyState
        title="Aún no tienes conversaciones"
        message="Cuando conectes con alguien, podréis hablar aquí."
        actionLabel="Ir a Para ti"
        onAction={() => router.push('/recommendations')}
      />
    );
  } else {
    body = (
      <View testID="conversation-list">
        <PushPrompt />
        {items.map((c) => (
          <Row key={c.id} conversation={c} now={now} onOpen={() => router.push(`/chat/${c.id}`)} />
        ))}
        {query.hasNextPage ? (
          <Button
            label="Ver más"
            variant="soft"
            loading={query.isFetchingNextPage}
            onPress={() => void query.fetchNextPage()}
          />
        ) : null}
      </View>
    );
  }

  return (
    <Screen header={<ScreenHeader title="Mensajes" />} testID="messages-screen">
      {body}
    </Screen>
  );
}

/** 403 de capacidad restringida (el transporte ya avisó a `useSafetySignals`). */
function isForbidden(error: Error): boolean {
  const failure = (error as { failure?: { kind?: string; status?: number } }).failure;
  return failure?.kind === 'api' && failure.status === 403;
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    minHeight: MIN_TOUCH,
    paddingVertical: spacing.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
  avatar: { width: spacing.huge + spacing.xl, height: spacing.huge + spacing.xl },
  line: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  dot: {
    minWidth: 22,
    height: 22,
    paddingHorizontal: spacing.xs + 2,
    borderRadius: radii.pill,
    backgroundColor: colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dotText: { fontSize: 12, lineHeight: 16 },
  notice: {
    gap: spacing.sm,
    backgroundColor: colors.primarySoft,
    borderRadius: radii.md,
    padding: spacing.md,
  },
});
