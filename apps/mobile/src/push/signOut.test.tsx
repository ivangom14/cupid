import AsyncStorage from '@react-native-async-storage/async-storage';
import { act, renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';

import type { ApiTransport } from '@/data/api';
import { AuthApi } from '@/data/auth/authApi';
import { SessionManager } from '@/data/auth/sessionManager';
import type { TokenStore } from '@/data/auth/tokenStore';
import { HttpClient } from '@/data/http/client';
import { scopedKey } from '@/data/storageScope';
import { AuthProvider, type AuthServices } from '@/session/AuthProvider';
import { useAuth } from '@/session/authContext';
import { ACCOUNT_A, authResult, fakeResponse } from '@/test/fakeHttp';

const KEY = scopedKey({ kind: 'account', accountId: ACCOUNT_A.id }, 'push.device.v1');

it('al cerrar sesión da de baja el dispositivo ANTES de revocar la sesión', async () => {
  await AsyncStorage.clear();
  const order: string[] = [];
  const fetchImpl = jest.fn(async (url: string) => {
    if (url.endsWith('/auth/providers')) {
      return fakeResponse({ body: { apple: false, google: false, emailPassword: true } });
    }
    if (url.endsWith('/auth/logout')) order.push('logout');
    return fakeResponse({ body: authResult(1) });
  });
  const store: TokenStore = {
    usesCookie: false,
    getRefreshToken: () => Promise.resolve('refresh-0'),
    setRefreshToken: () => Promise.resolve(),
    clear: () => Promise.resolve(),
  };
  const http = new HttpClient({
    baseUrl: 'https://api.test',
    fetchImpl: fetchImpl as unknown as typeof fetch,
    platform: 'ios',
  });
  const manager = new SessionManager(http, store, { sleep: () => Promise.resolve() });
  const services: AuthServices = {
    api: new AuthApi(http, (spec) => manager.authorized(spec)),
    manager,
    social: { supports: () => false, getIdToken: () => Promise.reject(new Error('no')) },
    transport: {
      request: async (spec: { method: string; path: string }) => {
        order.push(`${spec.method} ${spec.path}`);
      },
    } as unknown as ApiTransport,
    demoAvailable: false,
  };
  const wrapper = ({ children }: { children: ReactNode }) => (
    <AuthProvider services={services}>{children}</AuthProvider>
  );
  const hook = await renderHook(() => useAuth(), { wrapper });
  await waitFor(() => expect(hook.result.current.status).toBe('signedIn'));
  await AsyncStorage.setItem(KEY, 'device-1');
  await act(() => hook.result.current.signOut());
  expect(order).toEqual(['DELETE /me/devices/device-1', 'logout']);
  expect(await AsyncStorage.getItem(KEY)).toBeNull();
});
