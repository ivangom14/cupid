import { AuthError } from '@/domain/auth/types';
import { authResult, fakeResponse, problem } from '@/test/fakeHttp';

import { HttpClient } from '../http/client';
import { SessionManager } from './sessionManager';
import type { TokenStore } from './tokenStore';

const NOW = Date.parse('2026-12-09T12:00:00Z');

function memoryStore(
  initial: string | null = null,
  usesCookie = false,
): TokenStore & { value: string | null } {
  const store = {
    value: initial,
    usesCookie,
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

type Handler = (url: string, init: RequestInit) => Promise<Response>;

function setup(handler: Handler, store = memoryStore('refresh-0'), platform = 'ios') {
  const fetchImpl = jest.fn(handler);
  const http = new HttpClient({
    baseUrl: 'https://api.test',
    fetchImpl: fetchImpl as unknown as typeof fetch,
    platform,
  });
  const sleep = jest.fn(() => Promise.resolve());
  const manager = new SessionManager(http, store, { now: () => NOW, sleep });
  const calls = (suffix: string) => fetchImpl.mock.calls.filter(([u]) => u.endsWith(suffix));
  const bearer = (init: RequestInit) => (init.headers as Record<string, string>).Authorization;
  return { manager, fetchImpl, store, sleep, calls, bearer };
}

const failureOf = async (p: Promise<unknown>) => {
  try {
    await p;
  } catch (e) {
    return (e as AuthError).failure;
  }
  throw new Error('expected rejection');
};

describe('SessionManager', () => {
  it('single-flight: N concurrent 401 token_expired trigger ONE refresh and each retries once', async () => {
    let refreshes = 0;
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    const { manager, calls, bearer, store } = setup(async (url, init) => {
      if (url.endsWith('/auth/refresh')) {
        refreshes += 1;
        await gate;
        return fakeResponse({ body: authResult(2, { now: NOW }) });
      }
      return bearer(init) === 'Bearer access-1'
        ? problem(401, 'token_expired')
        : fakeResponse({ body: { ok: true } });
    });
    await manager.adopt(authResult(1, { now: NOW }).tokens);

    const all = Promise.all(
      Array.from({ length: 8 }, () => manager.authorized({ method: 'GET', path: '/account' })),
    );
    // Deja que las 8 peticiones fallen con 401 y esperen la renovación compartida.
    await new Promise((r) => setTimeout(r, 20));
    release();
    await expect(all).resolves.toHaveLength(8);
    expect(refreshes).toBe(1);
    expect(calls('/account')).toHaveLength(16); // 8 originales + 8 reintentos (uno por petición)
    expect(store.value).toBe('refresh-2'); // rotado
  });

  it('never loops: if the retry also returns 401 the error propagates after one retry', async () => {
    const { manager, calls } = setup(async (url) =>
      url.endsWith('/auth/refresh')
        ? fakeResponse({ body: authResult(2, { now: NOW }) })
        : problem(401, 'token_expired'),
    );
    await manager.adopt(authResult(1, { now: NOW }).tokens);
    const f = await failureOf(manager.authorized({ method: 'GET', path: '/account' }));
    expect(f).toMatchObject({ kind: 'api', status: 401, code: 'token_expired' });
    expect(calls('/auth/refresh')).toHaveLength(1);
    expect(calls('/account')).toHaveLength(2);
  });

  it('refresh failing with 401 ends the session (expired), clears tokens and does not loop', async () => {
    const { manager, calls, store } = setup(async (url) =>
      url.endsWith('/auth/refresh')
        ? problem(401, 'session_revoked')
        : problem(401, 'token_expired'),
    );
    const ended = jest.fn();
    manager.onSessionEnded(ended);
    await manager.adopt(authResult(1, { now: NOW }).tokens);
    const f = await failureOf(manager.authorized({ method: 'GET', path: '/account' }));
    expect(f).toMatchObject({ status: 401, code: 'session_revoked' });
    expect(ended).toHaveBeenCalledWith('expired');
    expect(store.value).toBeNull();
    expect(manager.hasAccessToken).toBe(false);
    expect(calls('/auth/refresh')).toHaveLength(1);
    expect(calls('/account')).toHaveLength(1);
  });

  it('403 account_disabled on refresh ends the session as disabled', async () => {
    const { manager } = setup(async () => problem(403, 'account_disabled'));
    const ended = jest.fn();
    manager.onSessionEnded(ended);
    await failureOf(manager.refresh());
    expect(ended).toHaveBeenCalledWith('disabled');
  });

  it('retries once after 300 ms on 409 refresh_conflict', async () => {
    let n = 0;
    const { manager, sleep, calls } = setup(async () =>
      ++n === 1
        ? problem(409, 'refresh_conflict')
        : fakeResponse({ body: authResult(2, { now: NOW }) }),
    );
    await expect(manager.refresh()).resolves.toMatchObject({ tokens: { accessToken: 'access-2' } });
    expect(sleep).toHaveBeenCalledWith(300);
    expect(calls('/auth/refresh')).toHaveLength(2);
  });

  it('a second refresh_conflict is not retried again (and keeps the tokens)', async () => {
    const { manager, calls, store } = setup(async () => problem(409, 'refresh_conflict'));
    const f = await failureOf(manager.refresh());
    expect(f).toMatchObject({ status: 409, code: 'refresh_conflict' });
    expect(calls('/auth/refresh')).toHaveLength(2);
    expect(store.value).toBe('refresh-0');
  });

  it('proactive refresh when the access token expires in < 60 s', async () => {
    const { manager, calls, bearer } = setup(async (url) =>
      url.endsWith('/auth/refresh')
        ? fakeResponse({ body: authResult(2, { now: NOW }) })
        : fakeResponse({ body: {} }),
    );
    await manager.adopt(authResult(1, { now: NOW, ttlMs: 30_000 }).tokens);
    await manager.authorized({ method: 'GET', path: '/account' });
    expect(calls('/auth/refresh')).toHaveLength(1);
    expect(bearer(calls('/account')[0]![1])).toBe('Bearer access-2');
  });

  it('does not refresh when the access token is fresh', async () => {
    const { manager, calls } = setup(async () => fakeResponse({ body: {} }));
    await manager.adopt(authResult(1, { now: NOW }).tokens);
    await manager.authorized({ method: 'GET', path: '/account' });
    expect(calls('/auth/refresh')).toHaveLength(0);
  });

  it('a transient proactive-refresh failure keeps using a still-valid access token', async () => {
    const { manager, calls } = setup(async (url) =>
      url.endsWith('/auth/refresh')
        ? Promise.reject(new TypeError('offline'))
        : fakeResponse({ body: {} }),
    );
    await manager.adopt(authResult(1, { now: NOW, ttlMs: 30_000 }).tokens);
    await expect(manager.authorized({ method: 'GET', path: '/account' })).resolves.toEqual({});
    expect(calls('/account')).toHaveLength(1);
  });

  it('restore: no stored token (native) means no network call', async () => {
    const { manager, fetchImpl } = setup(async () => fakeResponse(), memoryStore(null));
    expect(await manager.restore()).toBeNull();
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it('restore: sends the stored refresh token and keeps the rotated one', async () => {
    const { manager, calls, store } = setup(async () =>
      fakeResponse({ body: authResult(5, { now: NOW }) }),
    );
    await manager.restore();
    expect(JSON.parse(calls('/auth/refresh')[0]![1].body as string)).toEqual({
      refreshToken: 'refresh-0',
    });
    expect(store.value).toBe('refresh-5');
  });

  it('web: refresh goes through the cookie (null body token) and nothing is persisted', async () => {
    const store = memoryStore(null, true);
    const { manager, calls } = setup(
      async () => fakeResponse({ body: authResult(5, { now: NOW, refresh: false }) }),
      store,
      'web',
    );
    await manager.restore();
    expect(JSON.parse(calls('/auth/refresh')[0]![1].body as string)).toEqual({
      refreshToken: null,
    });
    expect(calls('/auth/refresh')[0]![1].credentials).toBe('include');
    expect(store.value).toBeNull();
    expect(manager.hasAccessToken).toBe(true);
  });

  it('logout works without network and always clears local tokens', async () => {
    const { manager, store } = setup(async () => Promise.reject(new TypeError('offline')));
    await manager.adopt(authResult(1, { now: NOW }).tokens);
    await expect(manager.logout()).resolves.toEqual({ serverConfirmed: false });
    expect(store.value).toBeNull();
    expect(manager.hasAccessToken).toBe(false);
  });

  it('authorized without any session fails with not_authenticated without calling the network', async () => {
    const { manager, fetchImpl } = setup(async () => fakeResponse(), memoryStore(null));
    const f = await failureOf(manager.authorized({ method: 'GET', path: '/account' }));
    expect(f).toMatchObject({ status: 401, code: 'not_authenticated' });
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it.each(['session_revoked', 'not_authenticated', 'invalid_refresh_token'])(
    'a 401 %s on an authorized request tries one refresh; if it fails the session ends',
    async (code) => {
      const { manager, calls, store } = setup(async (url) =>
        url.endsWith('/auth/refresh') ? problem(401, 'session_revoked') : problem(401, code),
      );
      const ended = jest.fn();
      manager.onSessionEnded(ended);
      await manager.adopt(authResult(1, { now: NOW }).tokens);
      await failureOf(manager.authorized({ method: 'GET', path: '/account' }));
      expect(ended).toHaveBeenCalledWith('expired');
      expect(store.value).toBeNull();
      expect(calls('/auth/refresh')).toHaveLength(1);
      expect(calls('/account')).toHaveLength(1);
    },
  );

  it('a 401 session_revoked that persists after a successful refresh ends the session', async () => {
    const { manager, calls } = setup(async (url) =>
      url.endsWith('/auth/refresh')
        ? fakeResponse({ body: authResult(2, { now: NOW }) })
        : problem(401, 'session_revoked'),
    );
    const ended = jest.fn();
    manager.onSessionEnded(ended);
    await manager.adopt(authResult(1, { now: NOW }).tokens);
    await failureOf(manager.authorized({ method: 'GET', path: '/account' }));
    expect(ended).toHaveBeenCalledWith('expired');
    expect(calls('/auth/refresh')).toHaveLength(1);
    expect(calls('/account')).toHaveLength(2);
  });

  it('401 invalid_credentials (wrong password) does not touch the session', async () => {
    const { manager, calls } = setup(async () => problem(401, 'invalid_credentials'));
    const ended = jest.fn();
    manager.onSessionEnded(ended);
    await manager.adopt(authResult(1, { now: NOW }).tokens);
    await failureOf(manager.authorized({ method: 'PUT', path: '/account/password' }));
    expect(ended).not.toHaveBeenCalled();
    expect(calls('/auth/refresh')).toHaveLength(0);
    expect(manager.hasAccessToken).toBe(true);
  });
});
