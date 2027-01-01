import { fixtureKey } from '@/data/mock/scope';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { act, renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';

import { AuthApi } from '@/data/auth/authApi';
import { SessionManager } from '@/data/auth/sessionManager';
import type { TokenStore } from '@/data/auth/tokenStore';
import { HttpClient } from '@/data/http/client';
import { scopedKey } from '@/data/storageScope';
import { AuthError } from '@/domain/auth/types';
import { SocialSignInCancelled, type SocialSignIn } from '@/features/auth/social';
import { ACCOUNT_A, authResult, fakeResponse, problem } from '@/test/fakeHttp';

import { AuthProvider, combineProviders, type AuthServices } from './AuthProvider';
import { useAuth } from './authContext';

const LEGACY_DEMO_FLAG = 'cupii.auth.demo.v1';

type Handler = (url: string, init: RequestInit) => Promise<Response>;

function memoryStore(initial: string | null = null): TokenStore & { value: string | null } {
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

const SERVER_PROVIDERS = { apple: true, google: true, emailPassword: true };

function setup(
  handler: Handler,
  { token = null as string | null, social }: { token?: string | null; social?: SocialSignIn } = {},
) {
  const fetchImpl = jest.fn(async (url: string, init: RequestInit) => {
    if (url.endsWith('/auth/providers')) return fakeResponse({ body: SERVER_PROVIDERS });
    return handler(url, init);
  });
  const store = memoryStore(token);
  const http = new HttpClient({
    baseUrl: 'https://api.test',
    fetchImpl: fetchImpl as unknown as typeof fetch,
    platform: 'ios',
  });
  const manager = new SessionManager(http, store, { sleep: () => Promise.resolve() });
  const services: AuthServices = {
    api: new AuthApi(http, (spec) => manager.authorized(spec)),
    manager,
    social: social ?? { supports: () => false, getIdToken: () => Promise.reject(new Error('no')) },
  };
  const wrapper = ({ children }: { children: ReactNode }) => (
    <AuthProvider services={services}>{children}</AuthProvider>
  );
  return {
    wrapper,
    fetchImpl,
    store,
    calls: (s: string) => fetchImpl.mock.calls.filter(([u]) => u.endsWith(s)),
  };
}

const mount = async (h: ReturnType<typeof setup>) => {
  const hook = await renderHook(() => useAuth(), { wrapper: h.wrapper });
  await waitFor(() => expect(hook.result.current.status).not.toBe('loading'));
  return hook;
};

describe('AuthProvider', () => {
  beforeEach(() => AsyncStorage.clear());

  it('restores the session from the stored refresh token and exposes the account scope', async () => {
    const h = setup(async () => fakeResponse({ body: authResult(2) }), { token: 'refresh-1' });
    const hook = await mount(h);
    expect(hook.result.current.status).toBe('signedIn');
    expect(hook.result.current.account?.id).toBe(ACCOUNT_A.id);
    expect(hook.result.current.scope).toEqual({ kind: 'account', accountId: ACCOUNT_A.id });
    expect(h.store.value).toBe('refresh-2');
  });

  it('starts signedOut without a network call to refresh when nothing is stored', async () => {
    const h = setup(async () => fakeResponse());
    const hook = await mount(h);
    expect(hook.result.current.status).toBe('signedOut');
    expect(hook.result.current.scope).toBeNull();
    expect(h.calls('/auth/refresh')).toHaveLength(0);
  });

  it('a rejected stored session becomes expired and tokens are removed', async () => {
    const h = setup(async () => problem(401, 'session_expired'), { token: 'refresh-1' });
    const hook = await mount(h);
    expect(hook.result.current.status).toBe('expired');
    expect(h.store.value).toBeNull();
  });

  it('a disabled account on restore becomes disabled', async () => {
    const h = setup(async () => problem(403, 'account_disabled'), { token: 'refresh-1' });
    expect((await mount(h)).result.current.status).toBe('disabled');
  });

  it('does not block when the API is down at startup (offline; a legacy demo flag is ignored)', async () => {
    const down = async () => Promise.reject(new TypeError('offline'));
    const h = setup(down, { token: 'refresh-1' });
    expect((await mount(h)).result.current.status).toBe('offline');
    // C-02: la sesión guardada no se toca.
    expect(h.store.value).toBe('refresh-1');
    await AsyncStorage.setItem(LEGACY_DEMO_FLAG, 'true');
    const hook = await mount(setup(down));
    expect(hook.result.current.status).toBe('signedOut');
    expect(hook.result.current.scope).toBeNull();
  });

  it('signIn adopts the tokens; errors surface as AuthError and leave the state untouched', async () => {
    const h = setup(async (url) =>
      url.endsWith('/auth/login') ? problem(401, 'invalid_credentials') : fakeResponse(),
    );
    const hook = await mount(h);
    await act(async () => {
      await expect(hook.result.current.signIn('a@example.test', 'x')).rejects.toBeInstanceOf(
        AuthError,
      );
    });
    expect(hook.result.current.status).toBe('signedOut');
  });

  it('signIn success: signedIn, refresh token stored, legacy demo flag cleared', async () => {
    await AsyncStorage.setItem(LEGACY_DEMO_FLAG, 'true');
    const h = setup(async () => fakeResponse({ body: authResult(1) }));
    const hook = await mount(h);
    await act(() => hook.result.current.signIn('a@example.test', 'pw'));
    expect(hook.result.current.status).toBe('signedIn');
    expect(h.store.value).toBe('refresh-1');
    expect(await AsyncStorage.getItem(LEGACY_DEMO_FLAG)).toBeNull();
  });

  it('signOut works without network, clears tokens and keeps local data', async () => {
    const h = setup(
      async (url) =>
        url.endsWith('/auth/refresh')
          ? fakeResponse({ body: authResult(2) })
          : Promise.reject(new TypeError('offline')),
      { token: 'refresh-1' },
    );
    const hook = await mount(h);
    const key = scopedKey({ kind: 'account', accountId: ACCOUNT_A.id }, 'roles.v1');
    await AsyncStorage.setItem(key, '["cupid"]');
    await act(() => hook.result.current.signOut());
    expect(hook.result.current.status).toBe('signedOut');
    expect(hook.result.current.scope).toBeNull();
    expect(h.store.value).toBeNull();
    expect(await AsyncStorage.getItem(key)).toBe('["cupid"]');
  });

  it('deleteAccount deletes only its own scope and clears the session', async () => {
    const h = setup(
      async (url) => {
        if (url.endsWith('/auth/refresh')) return fakeResponse({ body: authResult(2) });
        if (url.endsWith('/account/deletion'))
          return fakeResponse({
            status: 202,
            body: { status: 'deleted', receiptToken: 'recibo-1', storageCleanupPending: true },
          });
        return fakeResponse();
      },
      { token: 'refresh-1' },
    );
    const hook = await mount(h);
    const own = scopedKey({ kind: 'account', accountId: ACCOUNT_A.id }, 'roles.v1');
    const other = scopedKey({ kind: 'account', accountId: 'other' }, 'roles.v1');
    await AsyncStorage.multiSet([
      [own, 'x'],
      [other, 'y'],
      [fixtureKey('roles.v1'), 'z'],
    ]);
    await act(() => hook.result.current.deleteAccount('pw'));
    expect(hook.result.current.status).toBe('signedOut');
    expect(hook.result.current.deletion).toEqual({
      receiptToken: 'recibo-1',
      storageCleanupPending: true,
    });
    await act(async () => hook.result.current.clearDeletion?.());
    expect(hook.result.current.deletion).toBeNull();
    expect(await AsyncStorage.getItem(own)).toBeNull();
    expect(await AsyncStorage.getItem(other)).toBe('y');
    expect(await AsyncStorage.getItem(fixtureKey('roles.v1'))).toBe('z');
    expect(h.store.value).toBeNull();
  });

  it('removes legacy unscoped keys once at startup', async () => {
    await AsyncStorage.multiSet([
      ['cupii.roles.v1', '["cupid"]'],
      ['cupii.demo.my-profile.v2', '{}'],
    ]);
    await mount(setup(async () => fakeResponse()));
    expect(await AsyncStorage.getItem('cupii.roles.v1')).toBeNull();
    expect(await AsyncStorage.getItem('cupii.demo.my-profile.v2')).toBeNull();
  });

  it('a session ended mid-flight (refresh 401) moves the state to expired', async () => {
    let first = true;
    const h = setup(
      async (url) => {
        if (url.endsWith('/auth/refresh'))
          return first
            ? ((first = false), fakeResponse({ body: authResult(2) }))
            : problem(401, 'session_revoked');
        return problem(401, 'token_expired');
      },
      { token: 'refresh-1' },
    );
    const hook = await mount(h);
    await act(async () => {
      await expect(hook.result.current.listSessions()).rejects.toBeInstanceOf(AuthError);
    });
    expect(hook.result.current.status).toBe('expired');
    expect(hook.result.current.scope).toBeNull();
  });

  describe('social', () => {
    const social = (token: () => Promise<string>): SocialSignIn => ({
      supports: (p) => p === 'apple',
      getIdToken: jest.fn(token),
    });

    it('asks the server for a nonce, passes it to the adapter and exchanges the ID token', async () => {
      const adapter = social(() => Promise.resolve('id-token'));
      const h = setup(
        async (url) => {
          if (url.endsWith('/auth/oidc/nonce'))
            return fakeResponse({ body: { nonce: 'n-1', expiresAt: 'x' } });
          if (url.endsWith('/auth/oidc/apple')) return fakeResponse({ body: authResult(1) });
          return fakeResponse();
        },
        { social: adapter },
      );
      const hook = await mount(h);
      await act(() => hook.result.current.signInWithProvider('apple'));
      expect(adapter.getIdToken).toHaveBeenCalledWith('apple', 'n-1');
      expect(JSON.parse(h.calls('/auth/oidc/apple')[0]![1].body as string)).toMatchObject({
        idToken: 'id-token',
        nonce: 'n-1',
      });
      expect(hook.result.current.status).toBe('signedIn');
    });

    it('a cancelled sheet resolves without changing the state', async () => {
      const h = setup(
        async (url) =>
          url.endsWith('/auth/oidc/nonce')
            ? fakeResponse({ body: { nonce: 'n', expiresAt: 'x' } })
            : fakeResponse(),
        { social: social(() => Promise.reject(new SocialSignInCancelled())) },
      );
      const hook = await mount(h);
      await act(() => hook.result.current.signInWithProvider('apple'));
      expect(hook.result.current.status).toBe('signedOut');
      expect(h.calls('/auth/oidc/apple')).toHaveLength(0);
    });

    it('an unsupported provider fails with provider_disabled before touching the network', async () => {
      const h = setup(async () => fakeResponse());
      const hook = await mount(h);
      await act(async () => {
        await expect(hook.result.current.signInWithProvider('google')).rejects.toMatchObject({
          failure: { code: 'provider_disabled' },
        });
      });
      expect(h.calls('/auth/oidc/nonce')).toHaveLength(0);
    });

    it('providers combine server and client: google is always false in this phase', () => {
      const adapter: SocialSignIn = {
        supports: (p) => p === 'apple',
        getIdToken: () => Promise.reject(new Error()),
      };
      expect(combineProviders(SERVER_PROVIDERS, adapter)).toEqual({
        apple: true,
        google: false,
        emailPassword: true,
        phone: false,
        phoneRegions: [],
      });
      expect(
        combineProviders({ ...SERVER_PROVIDERS, phone: true, phoneRegions: ['ES'] }, adapter),
      ).toMatchObject({ phone: true, phoneRegions: ['ES'] });
      expect(combineProviders({ ...SERVER_PROVIDERS, apple: false }, adapter).apple).toBe(false);
      expect(combineProviders(SERVER_PROVIDERS, { ...adapter, supports: () => false }).apple).toBe(
        false,
      );
    });
  });

  it('teléfono: verifica, inicia sesión y actualiza los métodos de la cuenta', async () => {
    const linked = {
      ...ACCOUNT_A,
      methods: {
        ...ACCOUNT_A.methods,
        phone: { hint: '+34 ••• ••• 678', linkedAt: '2026-12-01T00:00:00Z' },
      },
    };
    const h = setup(async (url) => {
      if (url.endsWith('/auth/phone/verify')) return fakeResponse({ body: authResult(1) });
      if (url.endsWith('/account/phone') || url.endsWith('/account/password/setup')) {
        return fakeResponse({ body: linked });
      }
      return fakeResponse();
    });
    const hook = await mount(h);
    await act(() =>
      hook.result.current.verifyPhone({ phone: '612345678', region: 'ES', code: '123456' }),
    );
    expect(hook.result.current.status).toBe('signedIn');
    expect(h.store.value).toBe('refresh-1');
    await act(() => hook.result.current.linkPhone('612345678', 'ES', '123456'));
    expect(hook.result.current.account?.methods.phone?.hint).toBe('+34 ••• ••• 678');
    expect(h.calls('/account/phone')[0]?.[1].method).toBe('PUT');
    await act(() => hook.result.current.setPassword('una-contraseña-larga'));
    expect(h.calls('/account/password/setup')[0]?.[1].method).toBe('POST');
  });
});
