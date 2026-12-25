import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';

import { createApiNotificationsRepository } from '@/data/api';
import { scopedKey } from '@/data/storageScope';
import { installFakeNotifications, NID } from '@/features/notifications/testKit';
import { apiError, createFakeApi } from '@/test/fakeApi';

import { pushSupport } from './native';
import {
  forgetRegistration,
  resetRegistrationMemory,
  syncDevice,
  unregisterDevice,
} from './registration';

jest.mock('expo-constants', () => ({
  __esModule: true,
  default: {
    expoConfig: { version: '0.1.0', extra: { eas: { projectId: 'proj-1' } } },
    executionEnvironment: 'bare',
    appOwnership: null,
  },
}));

const native = jest.mocked(Notifications);
const KEY = scopedKey({ kind: 'account', accountId: 'acc-a' }, 'push.device.v1');
const TOKEN = 'ExponentPushToken[test-token-000000]';

const permission = (status: 'granted' | 'denied' | 'undetermined') =>
  native.getPermissionsAsync.mockResolvedValue({
    status,
    granted: status === 'granted',
    canAskAgain: status === 'undetermined',
  } as never);

function setup() {
  const api = createFakeApi();
  installFakeNotifications(api);
  return { api, repo: createApiNotificationsRepository(api.transport) };
}
const calls = (api: ReturnType<typeof createFakeApi>) =>
  api.calls.map((c) => `${c.method} ${c.path}`);

beforeEach(async () => {
  jest.clearAllMocks();
  resetRegistrationMemory();
  await AsyncStorage.clear();
});

describe('registro del dispositivo', () => {
  it('sin permiso no pide token ni llama a la API (y nunca abre el diálogo)', async () => {
    const { api, repo } = setup();
    permission('undetermined');
    await syncDevice(repo, 'acc-a');
    expect(api.calls).toHaveLength(0);
    expect(native.getExpoPushTokenAsync).not.toHaveBeenCalled();
    expect(native.requestPermissionsAsync).not.toHaveBeenCalled();
  });

  it('con permiso registra una vez y guarda solo el id, nunca el token', async () => {
    const { api, repo } = setup();
    permission('granted');
    await syncDevice(repo, 'acc-a');
    await syncDevice(repo, 'acc-a');
    expect(calls(api)).toEqual(['PUT /me/devices']);
    expect(api.calls[0]!.body).toEqual({
      token: TOKEN,
      platform: 'ios',
      permission: 'granted',
      appVersion: '0.1.0',
    });
    expect(native.getExpoPushTokenAsync).toHaveBeenCalledWith({ projectId: 'proj-1' });
    expect(await AsyncStorage.getItem(KEY)).toBe(NID(500));
    const stored = await AsyncStorage.multiGet(await AsyncStorage.getAllKeys());
    expect(JSON.stringify(stored)).not.toContain('PushToken');
  });

  it('reenvía si cambia el token o la cuenta', async () => {
    const { api, repo } = setup();
    permission('granted');
    await syncDevice(repo, 'acc-a');
    native.getExpoPushTokenAsync.mockResolvedValueOnce({
      type: 'expo',
      data: 'ExponentPushToken[rotated-000000]',
    });
    await syncDevice(repo, 'acc-a');
    await syncDevice(repo, 'acc-b');
    expect(calls(api)).toEqual(['PUT /me/devices', 'PUT /me/devices', 'PUT /me/devices']);
  });

  it('tras perder la sesión vuelve a registrar el mismo dispositivo', async () => {
    const { api, repo } = setup();
    permission('granted');
    await syncDevice(repo, 'acc-a');
    forgetRegistration();
    await syncDevice(repo, 'acc-a');
    expect(calls(api)).toEqual(['PUT /me/devices', 'PUT /me/devices']);
  });

  it('informa el permiso retirado con PATCH y olvida el id si el servidor no lo tiene', async () => {
    const { api, repo } = setup();
    permission('granted');
    await syncDevice(repo, 'acc-a');
    permission('denied');
    await syncDevice(repo, 'acc-a');
    await syncDevice(repo, 'acc-a');
    expect(calls(api)).toEqual(['PUT /me/devices', `PATCH /me/devices/${NID(500)}`]);
    expect(api.calls[1]!.body).toEqual({ permission: 'denied' });
    resetRegistrationMemory();
    api.failNext('PATCH', apiError(404, 'device_not_found'));
    await syncDevice(repo, 'acc-a');
    expect(await AsyncStorage.getItem(KEY)).toBeNull();
  });

  it('la baja borra el dispositivo, tolera fallos y sin id no llama', async () => {
    const { api } = setup();
    await unregisterDevice(api.transport, 'acc-a');
    expect(api.calls).toHaveLength(0);
    await AsyncStorage.setItem(KEY, 'dev-1');
    api.failNext('DELETE', apiError(500, 'internal'));
    await expect(unregisterDevice(api.transport, 'acc-a')).resolves.toBeUndefined();
    await unregisterDevice(api.transport, 'acc-a');
    expect(calls(api)).toEqual(['DELETE /me/devices/dev-1', 'DELETE /me/devices/dev-1']);
    expect(await AsyncStorage.getItem(KEY)).toBeNull();
    // La bandeja y el número del icono de la cuenta anterior se vacían (revisión C-05).
    expect(native.dismissAllNotificationsAsync).toHaveBeenCalled();
    expect(native.setBadgeCountAsync).toHaveBeenCalledWith(0);
  });

  it('web y Expo Go de Android no tienen push', () => {
    const os = Platform.OS;
    Object.defineProperty(Platform, 'OS', { configurable: true, get: () => 'web' });
    expect(pushSupport()).toBe('web');
    Object.defineProperty(Platform, 'OS', { configurable: true, get: () => os });
    expect(pushSupport()).toBe('supported');
  });
});
