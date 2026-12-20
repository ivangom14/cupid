// Fase 9: `freshAccessToken` entrega el token del primer frame del WebSocket del chat.
import { fakeResponse, authResult, problem } from '@/test/fakeHttp';

import { HttpClient } from '../http/client';
import { PROACTIVE_REFRESH_MS, SessionManager } from './sessionManager';
import type { TokenStore } from './tokenStore';

const NOW = Date.parse('2026-12-09T12:00:00Z');

function make(handler: (url: string) => Promise<Response>, refresh: string | null = 'refresh-0') {
  const store: TokenStore & { value: string | null } = {
    value: refresh,
    usesCookie: false,
    getRefreshToken: () => Promise.resolve(store.value),
    setRefreshToken: (t) => {
      store.value = t;
      return Promise.resolve();
    },
    clear: () => {
      store.value = null;
      return Promise.resolve();
    },
  };
  const fetchImpl = jest.fn((url: string) => handler(url));
  const http = new HttpClient({
    baseUrl: 'https://api.test',
    fetchImpl: fetchImpl as unknown as typeof fetch,
    platform: 'ios',
  });
  const manager = new SessionManager(http, store, {
    now: () => NOW,
    sleep: () => Promise.resolve(),
  });
  return { manager, fetchImpl, store };
}

describe('SessionManager.freshAccessToken', () => {
  it('returns the current token without touching the network when it is still valid', async () => {
    const { manager, fetchImpl } = make(() => Promise.resolve(fakeResponse({ body: {} })));
    await manager.adopt(authResult(1, { now: NOW }).tokens);
    await expect(manager.freshAccessToken()).resolves.toBe('access-1');
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it('renews it when it is about to expire', async () => {
    const { manager, fetchImpl } = make(() =>
      Promise.resolve(fakeResponse({ body: authResult(2, { now: NOW }) })),
    );
    await manager.adopt(authResult(1, { now: NOW, ttlMs: PROACTIVE_REFRESH_MS - 1000 }).tokens);
    await expect(manager.freshAccessToken()).resolves.toBe('access-2');
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it('forces a renewal after a 4401 even if the token looks valid', async () => {
    const { manager } = make(() =>
      Promise.resolve(fakeResponse({ body: authResult(2, { now: NOW }) })),
    );
    await manager.adopt(authResult(1, { now: NOW }).tokens);
    await expect(manager.freshAccessToken({ force: true })).resolves.toBe('access-2');
  });

  it('returns null with no session, and throws if the renewal is rejected (session revoked)', async () => {
    const none = make(() => Promise.resolve(fakeResponse({ body: {} })), null);
    await expect(none.manager.freshAccessToken()).resolves.toBeNull();
    const revoked = make(() => Promise.resolve(problem(401, 'invalid_refresh_token')));
    await revoked.manager.adopt(authResult(1, { now: NOW }).tokens);
    await expect(revoked.manager.freshAccessToken({ force: true })).rejects.toBeDefined();
    await expect(revoked.manager.freshAccessToken()).resolves.toBeNull();
  });
});
