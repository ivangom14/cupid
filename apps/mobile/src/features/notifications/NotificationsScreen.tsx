import { useRouter } from 'expo-router';
import { useState } from 'react';
import { FlatList, RefreshControl, StyleSheet, View } from 'react-native';

import { AppText, Button, EmptyState, ErrorState, LoadingState } from '@/components';
import { colors, spacing } from '@/design';
import { EMPTY_CENTER_MESSAGE, targetRoute, type NotificationView } from '@/domain/notifications';
import { ConnectionError } from '@/domain/profile';
import { useSession } from '@/session/SessionProvider';

import {
  useMarkAllRead,
  useMarkRead,
  useNotificationList,
  useNotificationsRepository,
  useUnreadCount,
} from './hooks';
import { NotificationRow } from './NotificationRow';
import { NotificationsAccountsOnly, NotificationsPage } from './NotificationsPage';

const OFFLINE = 'Sin conexión. Mostramos lo que ya teníamos.';

const isOffline = (error: unknown) => error instanceof ConnectionError && error.kind === 'network';

/**
 * Creación más reciente (hora del servidor) de lo ya visto en la primera página: el servidor marca
 * por `createdAt`, así que una agrupada actualizada después no arrastra a otras no vistas (C-08).
 */
const newestSeen = (items: NotificationView[]): string | null =>
  items.reduce<string | null>(
    (top, n) => (top === null || Date.parse(n.createdAt) > Date.parse(top) ? n.createdAt : top),
    null,
  );

/** `/notifications`: el centro de notificaciones (solo cuentas). */
export function NotificationsScreen() {
  const router = useRouter();
  const repo = useNotificationsRepository();
  const { roles } = useSession();
  const query = useNotificationList();
  const unread = useUnreadCount();
  const markRead = useMarkRead();
  const markAll = useMarkAllRead();
  const [refreshing, setRefreshing] = useState(false);
  const now = new Date();

  const items = query.data?.pages.flatMap((p) => p.items) ?? [];
  const count = unread.data?.unreadCount ?? query.data?.pages[0]?.unreadCount ?? 0;

  const refresh = async () => {
    setRefreshing(true);
    await Promise.all([query.refetch(), unread.refetch()]);
    setRefreshing(false);
  };

  const open = (item: NotificationView) => {
    if (item.readAt === null) markRead.mutate(item);
    if (item.expired || !item.targetAvailable) return;
    const route = targetRoute(item.target, roles);
    if (route) router.push(route);
  };

  let body;
  if (!repo) body = <NotificationsAccountsOnly />;
  else if (query.isPending) body = <LoadingState label="Cargando tus notificaciones…" />;
  else if (!query.data) {
    body = (
      <ErrorState
        message={
          isOffline(query.error)
            ? 'Parece que no tienes conexión. Comprueba la red y vuelve a intentarlo.'
            : 'No hemos podido cargar tus notificaciones.'
        }
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    body = (
      <FlatList
        data={items}
        keyExtractor={(n) => n.id}
        renderItem={({ item }) => (
          <NotificationRow item={item} now={now} onPress={() => open(item)} />
        )}
        contentContainerStyle={styles.list}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => void refresh()}
            tintColor={colors.primary}
          />
        }
        onEndReached={() => {
          if (query.hasNextPage && !query.isFetchingNextPage && !query.isError) {
            void query.fetchNextPage();
          }
        }}
        ListEmptyComponent={<EmptyState title="Nada por ahora" message={EMPTY_CENTER_MESSAGE} />}
        ListFooterComponent={
          query.hasNextPage ? (
            <Button
              label="Ver más"
              variant="soft"
              loading={query.isFetchingNextPage}
              onPress={() => void query.fetchNextPage()}
              testID="notifications-more"
            />
          ) : undefined
        }
        testID="notification-list"
      />
    );
  }

  return (
    <NotificationsPage
      title="Notificaciones"
      testID="notifications-screen"
      scroll={false}
      footer={
        repo ? (
          <>
            <Button
              label="Marcar todas como leídas"
              variant="secondary"
              disabled={count === 0 || items.length === 0}
              loading={markAll.isPending}
              onPress={() => markAll.mutate(newestSeen(query.data?.pages[0]?.items ?? []) ?? null)}
              testID="notifications-read-all"
            />
            <Button
              label="Preferencias"
              variant="ghost"
              icon="settings-outline"
              onPress={() => router.push('/notifications/settings')}
              testID="notifications-settings"
            />
          </>
        ) : undefined
      }
    >
      <View style={styles.flex}>
        {query.data && query.isError ? (
          <AppText variant="bodyStrong" accessibilityRole="alert" testID="notifications-stale">
            {isOffline(query.error) ? OFFLINE : 'No hemos podido actualizar la lista.'}
          </AppText>
        ) : null}
        {markRead.isError || markAll.isError ? (
          <AppText variant="bodyStrong" accessibilityRole="alert" testID="notifications-mark-error">
            No hemos podido marcarla como leída. Inténtalo de nuevo.
          </AppText>
        ) : null}
        {query.data ? (
          <View style={styles.toolbar}>
            <Button
              label="Actualizar"
              variant="ghost"
              icon="refresh"
              onPress={() => void refresh()}
              testID="notifications-refresh"
            />
          </View>
        ) : null}
        {body}
      </View>
    </NotificationsPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, gap: spacing.sm },
  toolbar: { flexDirection: 'row', justifyContent: 'flex-end' },
  list: { gap: spacing.xs },
});
