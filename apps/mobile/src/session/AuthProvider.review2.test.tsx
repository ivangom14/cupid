// Revisión de seguridad 2: la demo nunca toca la API ni crea identidad real; el catálogo
// sintético no puede convertirse en una cuenta.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { act, renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';

import { AuthApi } from '@/data/auth/authApi';
import { SessionManager } from '@/data/auth/sessionManager';
import type { TokenStore } from '@/data/auth/tokenStore';
import { HttpClient } from '@/data/http/client';
import { identities } from '@/data/mock/fixtures';
import { AuthError } from '@/domain/auth/types';
import { fakeResponse } from '@/test/fakeHttp';

import { AuthProvider, DEMO_FLAG_KEY, type AuthServices } from './AuthProvider';
import { useAuth } from './authContext';

function setup() {
  const fetchImpl = jest.fn(async (_url: string) => fakeResponse({ body: {} }));
  const store: TokenStore = {
    usesCookie: false,
    getRefreshToken: () => Promise.resolve(null),
    setRefreshToken: () => Promise.resolve(),
    clear: () => Promise.resolve(),
  };
  const http = new HttpClient({
    baseUrl: 'https://api.test',
    fetchImpl: fetchImpl as unknown as typeof fetch,
    platform: 'ios',
  });
  const manager = new SessionManager(http, store);
  const services: AuthServices = {
    api: new AuthApi(http, (spec) => manager.authorized(spec)),
    manager,
    social: { supports: () => false, getIdToken: () => Promise.reject(new Error('no')) },
    demoAvailable: true,
  };
  const wrapper = ({ children }: { children: ReactNode }) => (
    <AuthProvider services={services}>{children}</AuthProvider>
  );
  return { wrapper, fetchImpl, manager };
}

const mount = async (h: ReturnType<typeof setup>) => {
  const hook = await renderHook(() => useAuth(), { wrapper: h.wrapper });
  await waitFor(() => expect(hook.result.current.status).not.toBe('loading'));
  return hook;
};

describe('modo demo y API', () => {
  beforeEach(() => AsyncStorage.clear());

  it('arrancar en demo no hace ninguna petición de red', async () => {
    await AsyncStorage.setItem(DEMO_FLAG_KEY, 'true');
    const h = setup();
    const hook = await mount(h);
    expect(hook.result.current.status).toBe('demo');
    expect(hook.result.current.account).toBeNull();
    expect(hook.result.current.scope).toEqual({ kind: 'demo' });
    expect(h.fetchImpl).not.toHaveBeenCalled();
    expect(h.manager.hasAccessToken).toBe(false);
  });

  it('entrar en demo desde la pantalla de acceso no llama a la API', async () => {
    const h = setup();
    const hook = await mount(h);
    h.fetchImpl.mockClear();
    await act(() => hook.result.current.enterDemo());
    expect(hook.result.current.status).toBe('demo');
    expect(h.fetchImpl).not.toHaveBeenCalled();
  });

  it('al salir de una demo arrancada sin red de proveedores, se piden solo los proveedores', async () => {
    await AsyncStorage.setItem(DEMO_FLAG_KEY, 'true');
    const h = setup();
    const hook = await mount(h);
    await act(() => hook.result.current.leaveDemo());
    await waitFor(() => expect(h.fetchImpl).toHaveBeenCalled());
    for (const [url] of h.fetchImpl.mock.calls) expect(url).toMatch(/\/auth\/providers$/);
  });

  it('en demo, toda operación de cuenta falla localmente sin red', async () => {
    await AsyncStorage.setItem(DEMO_FLAG_KEY, 'true');
    const h = setup();
    const hook = await mount(h);
    const c = hook.result.current;
    const attempts: Promise<unknown>[] = [
      c.declareAge('1990-01-01', true),
      c.updateConsents([]),
      c.changePassword('a', 'b'),
      c.listSessions(),
      c.revokeSession('x'),
      c.revokeOtherSessions(),
      c.unlinkProvider('google'),
      c.deleteAccount('pw'),
      c.requestVerificationEmail(),
    ];
    for (const attempt of attempts) {
      await expect(attempt).rejects.toBeInstanceOf(AuthError);
    }
    expect(await c.refreshAccount()).toBeNull();
    expect(h.fetchImpl).not.toHaveBeenCalled();
    expect(hook.result.current.status).toBe('demo'); // y no se ha salido de la demo
  });
});

describe('catálogo sintético', () => {
  it('ninguna identidad del catálogo lleva correo, credenciales, tokens ni id de cuenta', () => {
    expect(identities.length).toBeGreaterThan(0);
    const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
    for (const identity of identities) {
      const json = JSON.stringify(identity);
      expect(json).not.toMatch(/@/);
      expect(Object.keys(identity).join(' ')).not.toMatch(
        /mail|password|token|secret|account|session|credential/i,
      );
      expect(identity.id).not.toMatch(uuid); // jamás un id con forma de cuenta real
    }
  });

  it('el ámbito demo nunca coincide con el de una cuenta (ids de cuenta son UUID)', () => {
    for (const identity of identities) {
      expect(['demo']).not.toContain(identity.id);
    }
  });
});
