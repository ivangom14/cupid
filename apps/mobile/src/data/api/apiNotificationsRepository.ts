// Repositorio de notificaciones (Fase 12, cuentas). El servidor crea y decide; aquí solo se
// consulta, se marca como leído, se guardan preferencias y se registra el dispositivo. La identidad
// sale del token: ninguna petición lleva ids de cuenta. Tras `dispose` nada sale ni resuelve.
import type {
  DeviceList,
  DeviceRegistrationIn,
  DeviceUpdateIn,
  DeviceView,
  NotificationPage,
  NotificationPreferences,
  NotificationPreferencesIn,
  NotificationView,
  PauseIn,
  ReadAllIn,
  ReadAllOut,
  UnreadCount,
} from '@/contracts/api.generated';
import { AuthError } from '@/domain/auth/types';
import { NotificationsError, type NotificationsError as Failure } from '@/domain/notifications';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';

import type { NotificationsRepository } from '../repositories';
import type { ApiTransport } from './transport';

const CODES: readonly Failure['code'][] = [
  'notification_not_found',
  'device_not_found',
  'invalid_token',
  'invalid_time_zone',
  'invalid_cursor',
  'version_conflict',
  'rate_limited',
];

/** Por `code` (o 429); 5xx/408/red ⇒ `ConnectionError` (recuperable). Nunca el texto del servidor. */
export function translateNotificationsError(error: unknown): unknown {
  if (!(error instanceof AuthError)) return error;
  const f = error.failure;
  if (f.kind !== 'api') return new ConnectionError(f.kind);
  const code = CODES.find((c) => c === (f.code as string));
  if (code) return new NotificationsError(code, f.retryAfterSeconds ?? null);
  if (f.status === 429) return new NotificationsError('rate_limited', f.retryAfterSeconds ?? null);
  if (f.status >= 500 || f.status === 408) return new ConnectionError('unavailable');
  return error;
}

export interface ApiNotificationsRepository extends NotificationsRepository {
  dispose(): void;
}

export function createApiNotificationsRepository(
  transport: ApiTransport,
): ApiNotificationsRepository {
  const controller = new AbortController();
  const guard = async <T>(spec: Parameters<ApiTransport['request']>[0]): Promise<T> => {
    if (controller.signal.aborted) throw new ScopeDisposedError();
    let result: T;
    try {
      result = await transport.request<T>(spec);
    } catch (error) {
      if (controller.signal.aborted) throw new ScopeDisposedError();
      throw translateNotificationsError(error);
    }
    if (controller.signal.aborted) throw new ScopeDisposedError();
    return result;
  };
  const get = <T>(path: string) => guard<T>({ method: 'GET', path });
  const enc = encodeURIComponent;

  return {
    list: (cursor) =>
      get<NotificationPage>(
        cursor ? `/me/notifications?cursor=${enc(cursor)}` : '/me/notifications',
      ),
    unreadCount: () => get<UnreadCount>('/me/notifications/unread-count'),
    get: (id) => get<NotificationView>(`/me/notifications/${enc(id)}`),
    markRead: (id) =>
      guard<NotificationView>({ method: 'PUT', path: `/me/notifications/${enc(id)}/read` }),
    markAllRead: (upTo) =>
      guard<ReadAllOut>({
        method: 'PUT',
        path: '/me/notifications/read-all',
        body: (upTo ? { upTo } : {}) satisfies ReadAllIn,
      }),
    getPreferences: () => get<NotificationPreferences>('/me/notification-preferences'),
    updatePreferences: (input: NotificationPreferencesIn) =>
      guard<NotificationPreferences>({
        method: 'PUT',
        path: '/me/notification-preferences',
        body: input,
      }),
    pause: (hours) =>
      guard<NotificationPreferences>({
        method: 'PUT',
        path: '/me/notification-preferences/pause',
        body: { hours } satisfies PauseIn,
      }),
    listDevices: () => get<DeviceList>('/me/devices'),
    registerDevice: (input: DeviceRegistrationIn) =>
      guard<DeviceView>({ method: 'PUT', path: '/me/devices', body: input }),
    updateDevice: (id, input: DeviceUpdateIn) =>
      guard<DeviceView>({ method: 'PATCH', path: `/me/devices/${enc(id)}`, body: input }),
    deleteDevice: (id) => guard<void>({ method: 'DELETE', path: `/me/devices/${enc(id)}` }),
    dispose: () => controller.abort(),
  };
}
