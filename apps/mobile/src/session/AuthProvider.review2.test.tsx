// Revisión de seguridad 2 (actualizada en la Fase 14): no hay modo demo; el catálogo sintético de
// las pruebas no puede convertirse en una cuenta.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';

import { AuthApi } from '@/data/auth/authApi';
import { SessionManager } from '@/data/auth/sessionManager';
import type { TokenStore } from '@/data/auth/tokenStore';
import { HttpClient } from '@/data/http/client';
import { identities } from '@/data/mock/fixtures';
import { AuthError } from '@/domain/auth/types';
import { fakeResponse } from '@/test/fakeHttp';

import { AuthProvider, type AuthServices } from './AuthProvider';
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

/** Marca local de la demo retirada (Fase 14). Si sigue en un dispositivo, se ignora y se borra. */
const LEGACY_DEMO_FLAG = 'cupii.auth.demo.v1';

describe('sin modo demo (Fase 14)', () => {
  beforeEach(() => AsyncStorage.clear());

  it('la API de sesión no ofrece entrar ni salir de una demo', async () => {
    const hook = await mount(setup());
    for (const gone of ['enterDemo', 'leaveDemo', 'demoAvailable']) {
      expect(gone in hook.result.current).toBe(false);
    }
  });

  it('una marca de demo antigua se ignora: se arranca sin sesión y se borra', async () => {
    await AsyncStorage.setItem(LEGACY_DEMO_FLAG, 'true');
    await AsyncStorage.setItem('cupii.scope.demo.roles.v1', '["cupid"]');
    const h = setup();
    const hook = await mount(h);
    expect(hook.result.current.status).toBe('signedOut');
    expect(hook.result.current.scope).toBeNull();
    expect(h.manager.hasAccessToken).toBe(false);
    await waitFor(async () => expect(await AsyncStorage.getItem(LEGACY_DEMO_FLAG)).toBeNull());
    expect(await AsyncStorage.getItem('cupii.scope.demo.roles.v1')).toBeNull();
  });

  it('sin sesión, toda operación de cuenta falla localmente sin red', async () => {
    const h = setup();
    const hook = await mount(h);
    h.fetchImpl.mockClear();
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
    expect(h.fetchImpl).not.toHaveBeenCalled();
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
});
