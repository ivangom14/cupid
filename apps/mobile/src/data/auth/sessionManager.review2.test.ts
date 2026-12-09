// Revisión de seguridad 2: una renovación en vuelo no puede resucitar ni pisar otra sesión.
import { authResult, ACCOUNT_B, fakeResponse, problem } from '@/test/fakeHttp';

import { HttpClient } from '../http/client';
import { SessionManager } from './sessionManager';
import type { TokenStore } from './tokenStore';

const NOW = Date.parse('2026-12-09T12:00:00Z');

function memoryStore(initial: string | null): TokenStore & { value: string | null } {
  const store = {
    value: initial,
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

type Handler = (url: string, init: RequestInit) => Promise<Response>;

function setup(handler: Handler, initial: string | null = 'refresh-0') {
  const fetchImpl = jest.fn(handler);
  const http = new HttpClient({
    baseUrl: 'https://api.test',
    fetchImpl: fetchImpl as unknown as typeof fetch,
    platform: 'ios',
  });
  const store = memoryStore(initial);
  const manager = new SessionManager(http, store, {
    now: () => NOW,
    sleep: () => Promise.resolve(),
  });
  return { manager, store, fetchImpl };
}

const flush = () => new Promise((r) => setTimeout(r, 10));

describe('SessionManager: renovación en vuelo frente a cierre de sesión y cambio de cuenta', () => {
  it('cerrar sesión mientras se renueva no deja la sesión viva en el dispositivo', async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    const { manager, store } = setup(async (url) => {
      if (url.endsWith('/auth/refresh')) {
        await gate;
        return fakeResponse({ body: authResult(2, { now: NOW }) });
      }
      return fakeResponse({ status: 204 }); // logout
    });
    const pending = manager.refresh().catch(() => undefined);
    await flush();
    await manager.logout();
    release();
    await pending;
    expect(store.value).toBeNull(); // el token rotado no se vuelve a guardar
    expect(manager.hasAccessToken).toBe(false);
  });

  it('una renovación de la cuenta A que termina tras iniciar sesión con B no pisa los tokens de B', async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    const refreshed = jest.fn();
    const { manager, store } = setup(async (url) => {
      if (url.endsWith('/auth/refresh')) {
        await gate;
        return fakeResponse({ body: authResult(2, { now: NOW }) }); // tokens de A
      }
      return fakeResponse({ status: 204 });
    });
    manager.onRefreshed(refreshed);
    const pending = manager.refresh().catch(() => undefined);
    await flush();
    await manager.logout();
    await manager.adopt(authResult(9, { now: NOW, account: ACCOUNT_B }).tokens); // entra B
    release();
    await pending;
    expect(store.value).toBe('refresh-9');
    expect(manager.hasAccessToken).toBe(true);
    expect(refreshed).not.toHaveBeenCalled(); // nadie recibe la cuenta A como «renovada»
  });

  it('el 401 tardío de la renovación de A no cierra ni borra la sesión de B', async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    const { manager, store } = setup(async (url) => {
      if (url.endsWith('/auth/refresh')) {
        await gate;
        return problem(401, 'session_revoked'); // A ya estaba revocada por el cierre de sesión
      }
      return fakeResponse({ status: 204 });
    });
    const ended = jest.fn();
    manager.onSessionEnded(ended);
    const pending = manager.refresh().catch(() => undefined);
    await flush();
    await manager.logout();
    await manager.adopt(authResult(9, { now: NOW, account: ACCOUNT_B }).tokens);
    release();
    await pending;
    expect(ended).not.toHaveBeenCalled();
    expect(store.value).toBe('refresh-9');
    expect(manager.hasAccessToken).toBe(true);
  });

  it('tras cerrar sesión, una nueva renovación no reutiliza la promesa en vuelo de la anterior', async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    let calls = 0;
    const { manager } = setup(async (url) => {
      if (url.endsWith('/auth/refresh')) {
        calls += 1;
        if (calls === 1) await gate;
        return fakeResponse({ body: authResult(calls + 1, { now: NOW }) });
      }
      return fakeResponse({ status: 204 });
    });
    const first = manager.refresh().catch(() => undefined);
    await flush();
    await manager.logout();
    await manager.adopt(authResult(5, { now: NOW }).tokens);
    const second = await manager.refresh();
    expect(calls).toBe(2);
    expect(second.tokens.accessToken).toBe('access-3');
    release();
    await first;
    expect(manager.hasAccessToken).toBe(true);
  });
});
