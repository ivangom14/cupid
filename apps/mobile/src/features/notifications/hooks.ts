import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
  type QueryClient,
} from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type { NotificationsRepository } from '@/data/repositories';
import type {
  NotificationPage,
  NotificationPreferences,
  NotificationView,
  UnreadCount,
} from '@/domain/notifications';
import { useAppActive } from '@/features/chat/hooks';

/** Las claves no llevan la cuenta: la caché global se vacía al cambiar de ámbito. */
export const NOTIFICATIONS_LIST_KEY = ['notifications', 'list'] as const;
export const UNREAD_KEY = ['notifications', 'unread'] as const;
export const PREFERENCES_KEY = ['notifications', 'preferences'] as const;
export const DEVICES_KEY = ['notifications', 'devices'] as const;

export const UNREAD_POLL_MS = 60_000;

const none = () => Promise.reject(new Error('No notifications source.'));

/** Repositorio de notificaciones (solo cuentas); `undefined` en la demo. */
export function useNotificationsRepository(): NotificationsRepository | undefined {
  return useRepositories().notifications;
}

export function invalidateNotifications(qc: QueryClient): void {
  void qc.invalidateQueries({ queryKey: UNREAD_KEY });
  void qc.invalidateQueries({ queryKey: NOTIFICATIONS_LIST_KEY });
}

/** Recarga el contador solo si está obsoleto (al cambiar de pantalla). */
export function refreshUnread(qc: QueryClient): void {
  void qc.refetchQueries({ queryKey: UNREAD_KEY, type: 'active', stale: true });
}

/** Contador de no leídas: al montar, al volver a primer plano y cada 60 s con la app visible. */
export function useUnreadCount() {
  const repo = useNotificationsRepository();
  const active = useAppActive();
  return useQuery({
    queryKey: UNREAD_KEY,
    queryFn: (): Promise<UnreadCount> => (repo ? repo.unreadCount() : none()),
    enabled: repo !== undefined && active,
    staleTime: 10_000,
    refetchInterval: active ? UNREAD_POLL_MS : false,
    retry: false,
  });
}

export function useNotificationList() {
  const repo = useNotificationsRepository();
  return useInfiniteQuery({
    queryKey: NOTIFICATIONS_LIST_KEY,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }): Promise<NotificationPage> => (repo ? repo.list(pageParam) : none()),
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    enabled: repo !== undefined,
    staleTime: 10_000,
    retry: 1,
    retryDelay: 500,
  });
}

type ListData = InfiniteData<NotificationPage>;

function patchItems(qc: QueryClient, patch: (item: NotificationView) => NotificationView): void {
  qc.setQueryData<ListData>(NOTIFICATIONS_LIST_KEY, (data) =>
    data ? { ...data, pages: data.pages.map((p) => ({ ...p, items: p.items.map(patch) })) } : data,
  );
}

function shiftUnread(qc: QueryClient, delta: number): void {
  qc.setQueryData<UnreadCount>(UNREAD_KEY, (old) =>
    old && !old.unreadCapped ? { ...old, unreadCount: Math.max(0, old.unreadCount + delta) } : old,
  );
}

/** Marcar una como leída: optimista y con reversión si el servidor no lo registra. */
export function useMarkRead() {
  const repo = useNotificationsRepository();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (item: NotificationView) => (repo ? repo.markRead(item.id) : none()),
    onMutate: async (item) => {
      await qc.cancelQueries({ queryKey: NOTIFICATIONS_LIST_KEY });
      patchItems(qc, (n) => (n.id === item.id ? { ...n, readAt: new Date().toISOString() } : n));
      shiftUnread(qc, -1);
    },
    onError: (_error, item) => {
      patchItems(qc, (n) => (n.id === item.id ? { ...n, readAt: null } : n));
      shiftUnread(qc, 1);
    },
    onSettled: () => void qc.invalidateQueries({ queryKey: UNREAD_KEY }),
  });
}

/** `upTo`: el instante (del servidor) de lo más reciente que se ha visto; lo posterior no se toca. */
export function useMarkAllRead() {
  const repo = useNotificationsRepository();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (upTo: string | null) => (repo ? repo.markAllRead(upTo) : none()),
    onSuccess: ({ unreadCount, unreadCapped }) => {
      qc.setQueryData<UnreadCount>(UNREAD_KEY, { unreadCount, unreadCapped });
      invalidateNotifications(qc);
    },
  });
}

export function usePreferences() {
  const repo = useNotificationsRepository();
  return useQuery({
    queryKey: PREFERENCES_KEY,
    queryFn: (): Promise<NotificationPreferences> => (repo ? repo.getPreferences() : none()),
    enabled: repo !== undefined,
    staleTime: 0,
    retry: false,
  });
}

export function useDevices() {
  const repo = useNotificationsRepository();
  return useQuery({
    queryKey: DEVICES_KEY,
    queryFn: () => (repo ? repo.listDevices() : none()),
    enabled: repo !== undefined,
    staleTime: 30_000,
    retry: false,
  });
}
