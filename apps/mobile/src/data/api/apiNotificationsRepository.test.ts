import { NotificationsError } from '@/domain/notifications';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { AuthError } from '@/domain/auth/types';
import { apiError, createFakeApi } from '@/test/fakeApi';
import { installFakeNotifications, NID, notification } from '@/features/notifications/testKit';

import { createApiNotificationsRepository } from './apiNotificationsRepository';

function setup() {
  const api = createFakeApi();
  installFakeNotifications(api, { items: [notification(1)] });
  return { api, repo: createApiNotificationsRepository(api.transport) };
}

describe('apiNotificationsRepository', () => {
  it('usa las rutas del contrato, sin ids de cuenta', async () => {
    const { api, repo } = setup();
    await repo.list();
    await repo.list('a b');
    await repo.unreadCount();
    await repo.markRead(NID(1));
    await repo.markAllRead('2026-12-10T10:00:00Z');
    await repo.markAllRead();
    await repo.getPreferences();
    await repo.pause(8);
    await repo.updatePreferences({ expectedVersion: 1, pushMode: 'off' });
    await repo.registerDevice({ token: 't'.repeat(12), platform: 'ios', permission: 'granted' });
    await repo.listDevices();
    await repo.updateDevice('d1', { permission: 'denied' });
    await repo.deleteDevice('d1');
    expect(api.calls.map((c) => `${c.method} ${c.path}`)).toEqual([
      'GET /me/notifications',
      'GET /me/notifications?cursor=a%20b',
      'GET /me/notifications/unread-count',
      `PUT /me/notifications/${NID(1)}/read`,
      'PUT /me/notifications/read-all',
      'PUT /me/notifications/read-all',
      'GET /me/notification-preferences',
      'PUT /me/notification-preferences/pause',
      'PUT /me/notification-preferences',
      'PUT /me/devices',
      'GET /me/devices',
      'PATCH /me/devices/d1',
      'DELETE /me/devices/d1',
    ]);
    expect(api.calls[4]!.body).toEqual({ upTo: '2026-12-10T10:00:00Z' });
    expect(api.calls[5]!.body).toEqual({});
  });

  it('traduce los errores sin exponer el texto del servidor', async () => {
    const { api, repo } = setup();
    api.failNext('GET /me/notification-preferences', apiError(409, 'version_conflict'));
    await expect(repo.getPreferences()).rejects.toEqual(new NotificationsError('version_conflict'));
    api.failNext('GET /me/devices', apiError(500, 'internal'));
    await expect(repo.listDevices()).rejects.toBeInstanceOf(ConnectionError);
    api.failNext('GET /me/devices', new AuthError({ kind: 'network' }));
    await expect(repo.listDevices()).rejects.toBeInstanceOf(ConnectionError);
  });

  it('tras dispose no sale ni resuelve nada', async () => {
    const { api, repo } = setup();
    repo.dispose();
    await expect(repo.list()).rejects.toBeInstanceOf(ScopeDisposedError);
    expect(api.calls).toHaveLength(0);
  });
});
