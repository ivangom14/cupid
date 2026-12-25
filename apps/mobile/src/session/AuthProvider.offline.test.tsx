// Fase 13: C-01 (cierre de sesión sin red) y C-02 (arranque sin red).
import AsyncStorage from '@react-native-async-storage/async-storage';
import { act, renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';

import { AuthApi } from '@/data/auth/authApi';
import { SessionManager } from '@/data/auth/sessionManager';
import {
  createCookieTokenStore,
  LOGOUT_PENDING_KEY,
  type TokenStore,
} from '@/data/auth/tokenStore';
import { HttpClient } from '@/data/http/client';
import { scopedKey } from '@/data/storageScope';
import { authResult, fakeResponse, problem, ACCOUNT_A } from '@/test/fakeHttp';

import { AuthProvider, RETRY_EVERY_MS, type AuthServices } from './AuthProvider';
import { useAuth } from './authContext';

interface Server {
  down: boolean;
  logoutDown: boolean;
  /** La cookie de sesión sigue viva en el navegador. */
  cookie: boolean;
}

function memoryStore(): TokenStore & { value: string | null } {
  const store = {
    value: 'refresh-1' as string | null,
    usesCookie: false,
    getRefreshToken: () => Promise.resolve(store.value),
    setRefreshToken: (t: string) => {
      store.value = t;
      return Promise.resolve();
    },
    clear: () => {
      store.value = null;
      return Promise.resolve();
    },
  };
  return store;
}

function setup(server: Server, store: TokenStore, platform: 'web' | 'ios') {
  const fetchImpl = jest.fn(async (url: string) => {
    if (server.down) throw new TypeError('offline');
    if (url.endsWith('/auth/providers')) {
      return fakeResponse({ body: { apple: false, google: false, emailPassword: true } });
    }
    if (url.endsWith('/auth/logout')) {
      if (server.logoutDown) return problem(503, 'unavailable');
      server.cookie = false;
      return fakeResponse({ status: 204 });
    }
    return server.cookie
      ? fakeResponse({ body: authResult(2) })
      : problem(401, 'invalid_refresh_token');
  });
  const http = new HttpClient({
    baseUrl: 'https://api.test',
    fetchImpl: fetchImpl as unknown as typeof fetch,
    platform,
  });
  const manager = new SessionManager(http, store, { sleep: () => Promise.resolve() });
  const services: AuthServices = {
    api: new AuthApi(http, (spec) => manager.authorized(spec)),
    manager,
    social: { supports: () => false, getIdToken: () => Promise.reject(new Error('no')) },
    demoAvailable: true,
  };
  const wrapper = ({ children }: { children: ReactNode }) => (
    <AuthProvider services={services}>{children}</AuthProvider>
  );
  const calls = (path: string) => fetchImpl.mock.calls.filter(([u]) => u.endsWith(path)).length;
  return { wrapper, calls, manager };
}

const mount = async (h: ReturnType<typeof setup>) => {
  const hook = await renderHook(() => useAuth(), { wrapper: h.wrapper });
  await waitFor(() => expect(hook.result.current.status).not.toBe('loading'));
  return hook;
};

describe('AuthProvider · sin conexión', () => {
  beforeEach(() => AsyncStorage.clear());

  it('C-01 web: sign-out with the API down ends the session and a reload never refreshes into it', async () => {
    const server: Server = { down: false, logoutDown: true, cookie: true };
    const first = setup(server, createCookieTokenStore(), 'web');
    const hook = await mount(first);
    expect(hook.result.current.status).toBe('signedIn');
    const local = scopedKey({ kind: 'account', accountId: ACCOUNT_A.id }, 'flag');
    await AsyncStorage.setItem(local, '1');

    await act(() => hook.result.current.signOut());
    expect(hook.result.current.status).toBe('signedOut');
    expect(hook.result.current.scope).toBeNull();
    expect(hook.result.current.signOutNotice).toBe('retrying');
    expect(first.manager.hasAccessToken).toBe(false);
    expect(await AsyncStorage.getItem(local)).toBeNull();
    expect(await AsyncStorage.getItem(LOGOUT_PENDING_KEY)).toBe('true');

    // Recarga con la API aún caída: no se renueva la sesión.
    const second = setup(server, createCookieTokenStore(), 'web');
    const reloaded = await mount(second);
    expect(reloaded.result.current.status).toBe('signedOut');
    expect(reloaded.result.current.signOutNotice).toBe('retrying');
    expect(second.calls('/auth/refresh')).toBe(0);

    // Recarga con la API de vuelta: primero se completa el cierre.
    server.logoutDown = false;
    const third = setup(server, createCookieTokenStore(), 'web');
    const after = await mount(third);
    expect(after.result.current.status).toBe('signedOut');
    expect(third.calls('/auth/logout')).toBe(1);
    expect(third.calls('/auth/refresh')).toBe(0);
    expect(server.cookie).toBe(false);
    expect(await AsyncStorage.getItem(LOGOUT_PENDING_KEY)).toBeNull();
  });

  it('C-01 web: the pending sign-out is retried while the app stays open', async () => {
    jest.useFakeTimers();
    try {
      const server: Server = { down: false, logoutDown: true, cookie: true };
      const h = setup(server, createCookieTokenStore(), 'web');
      const hook = await mount(h);
      await act(() => hook.result.current.signOut());
      server.logoutDown = false;
      await act(async () => jest.advanceTimersByTimeAsync(RETRY_EVERY_MS));
      expect(hook.result.current.signOutNotice).toBeNull();
      expect(server.cookie).toBe(false);
    } finally {
      jest.useRealTimers();
    }
  });

  it('C-01 native: the stored refresh token is deleted even if the server cannot be reached', async () => {
    const server: Server = { down: false, logoutDown: true, cookie: true };
    const store = memoryStore();
    const hook = await mount(setup(server, store, 'ios'));
    await act(() => hook.result.current.signOut());
    expect(store.value).toBeNull();
    expect(hook.result.current.status).toBe('signedOut');
    expect(hook.result.current.signOutNotice).toBe('unconfirmed');
  });

  it('C-02: starting without network is «offline», and retrying restores the session', async () => {
    const server: Server = { down: true, logoutDown: false, cookie: true };
    const store = memoryStore();
    const hook = await mount(setup(server, store, 'ios'));
    expect(hook.result.current.status).toBe('offline');
    expect(store.value).toBe('refresh-1');
    await act(() => hook.result.current.retrySession!());
    expect(hook.result.current.status).toBe('offline');
    server.down = false;
    await act(() => hook.result.current.retrySession!());
    expect(hook.result.current.status).toBe('signedIn');
  });

  it('C-02 web: an API failure is offline, a real 401 is signed out', async () => {
    const server: Server = { down: true, logoutDown: false, cookie: false };
    const offline = await mount(setup(server, createCookieTokenStore(), 'web'));
    expect(offline.result.current.status).toBe('offline');
    server.down = false;
    await act(() => offline.result.current.retrySession!());
    expect(offline.result.current.status).toBe('signedOut');
  });
});
