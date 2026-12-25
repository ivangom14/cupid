// Proveedor de autenticación (Fase 3). Implementa `AuthContextValue` (ver `authContext.ts`).
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

import type { AuthProviders, AuthResult } from '@/contracts/api.generated';
import { getEnv } from '@/config/env';
import { createApiTransport, type ApiTransport } from '@/data/api';
import { AuthApi } from '@/data/auth/authApi';
import { SessionManager } from '@/data/auth/sessionManager';
import { createTokenStore } from '@/data/auth/tokenStore';
import { HttpClient } from '@/data/http/client';
import { clearScope, purgeLegacyUnscopedKeys } from '@/data/storageScope';
import {
  AuthError,
  type Account,
  type AuthProvider as SocialProvider,
  type AuthStatus,
  type StorageScope,
} from '@/domain/auth/types';
import {
  createSocialSignIn,
  SocialSignInCancelled,
  type SocialSignIn,
} from '@/features/auth/social';
import { unregisterDevice } from '@/push/registration';

import { AuthContext, type AuthContextValue } from './authContext';

export const DEMO_FLAG_KEY = 'cupii.auth.demo.v1';

const NO_PROVIDERS: AuthProviders = { apple: false, google: false, emailPassword: true };

export interface AuthServices {
  api: AuthApi;
  manager: SessionManager;
  social: SocialSignIn;
  /** Transporte autenticado para los repositorios de la cuenta (Fase 4). */
  transport?: ApiTransport;
  /** Permitir el modo demo (por defecto `appEnv !== 'production'`). */
  demoAvailable: boolean;
}

export function createAuthServices(): AuthServices {
  const env = getEnv();
  const http = new HttpClient({ baseUrl: env.apiUrl });
  const manager = new SessionManager(http, createTokenStore());
  const api = new AuthApi(http, (spec) => manager.authorized(spec));
  const social = createSocialSignIn({ appleEnabled: env.appleSignIn });
  const transport = createApiTransport(manager, http);
  return { api, manager, social, transport, demoAvailable: env.appEnv !== 'production' };
}

/** Combina lo que ofrece el servidor con lo que este cliente sabe hacer. */
export function combineProviders(server: AuthProviders, social: SocialSignIn): AuthProviders {
  return {
    emailPassword: server.emailPassword,
    apple: server.apple && social.supports('apple'),
    google: server.google && social.supports('google'),
  };
}

async function readDemoFlag(): Promise<boolean> {
  try {
    return (await AsyncStorage.getItem(DEMO_FLAG_KEY)) === 'true';
  } catch {
    return false;
  }
}

export function AuthProvider({
  children,
  services,
}: {
  children: ReactNode;
  /** Inyectable en pruebas; por defecto se crea desde el entorno. */
  services?: AuthServices;
}) {
  const [{ api, manager, social, transport, demoAvailable }] = useState<AuthServices>(
    () => services ?? createAuthServices(),
  );

  const [status, setStatus] = useState<AuthStatus>('loading');
  const [account, setAccount] = useState<Account | null>(null);
  const [providers, setProviders] = useState<AuthProviders>(NO_PROVIDERS);
  const restoring = useRef(true);
  const providersLoaded = useRef(false);
  const accountRef = useRef<Account | null>(null);
  useEffect(() => {
    accountRef.current = account;
  }, [account]);

  const loadProviders = useCallback(async () => {
    try {
      const server = await api.providers();
      providersLoaded.current = true;
      setProviders(combineProviders(server, social));
    } catch {
      // Sin red: se conservan los valores por defecto (solo correo).
    }
  }, [api, social]);

  const setDemoFlag = useCallback(async (on: boolean) => {
    try {
      if (on) await AsyncStorage.setItem(DEMO_FLAG_KEY, 'true');
      else await AsyncStorage.removeItem(DEMO_FLAG_KEY);
    } catch {
      // best-effort
    }
  }, []);

  const signedIn = useCallback(
    (result: AuthResult) => {
      setAccount(result.account);
      setStatus('signedIn');
      void setDemoFlag(false);
    },
    [setDemoFlag],
  );

  // Arranque: limpieza de claves antiguas, restauración y proveedores (sin bloquearse por la red).
  useEffect(() => {
    let active = true;
    const offEnded = manager.onSessionEnded((reason) => {
      // En web, un 401 al restaurar solo significa «no hay cookie»: lo resuelve el arranque.
      if (restoring.current && manager.usesCookie) return;
      if (!active) return;
      setAccount(null);
      setStatus(reason === 'disabled' ? 'disabled' : 'expired');
    });
    const offRefreshed = manager.onRefreshed((result) => {
      if (active) setAccount(result.account);
    });
    void (async () => {
      await purgeLegacyUnscopedKeys();
      const demo = await readDemoFlag();
      const fallback: AuthStatus = demo && demoAvailable ? 'demo' : 'signedOut';
      // En demo no se toca la API (los proveedores se piden al salir, si hace falta).
      if (fallback !== 'demo') void loadProviders();
      let restored: AuthResult | null = null;
      try {
        restored = await manager.restore();
      } catch {
        // 401/403 (nativo) los traduce el listener a expired/disabled; con la red caída se sigue
        // sin sesión (o en demo) sin bloquear el arranque.
      }
      restoring.current = false;
      if (!active) return;
      if (restored) signedIn(restored);
      else setStatus((current) => (current === 'loading' ? fallback : current));
    })();
    return () => {
      active = false;
      offEnded();
      offRefreshed();
    };
  }, [manager, demoAvailable, loadProviders, signedIn]);

  // Al quedar sin sesión se vuelven a pedir los proveedores si el arranque no pudo.
  useEffect(() => {
    if ((status === 'signedOut' || status === 'expired') && !providersLoaded.current) {
      void loadProviders();
    }
  }, [status, loadProviders]);

  const accountId = account?.id ?? null;
  const scope = useMemo<StorageScope | null>(() => {
    if (status === 'demo') return { kind: 'demo' };
    if (status === 'signedIn' && accountId) return { kind: 'account', accountId };
    return null;
  }, [status, accountId]);

  const requireAccount = useCallback((): Account => {
    const current = accountRef.current;
    if (!current) throw new AuthError({ kind: 'api', status: 401, code: 'not_authenticated' });
    return current;
  }, []);

  const value = useMemo<AuthContextValue>(() => {
    const applyAccount = (next: Account) => {
      setAccount(next);
    };
    const withSocial = async <T,>(
      provider: SocialProvider,
      exchange: (idToken: string, nonce: string) => Promise<T>,
    ): Promise<T | null> => {
      if (!social.supports(provider)) {
        throw new AuthError({ kind: 'api', status: 404, code: 'provider_disabled' });
      }
      const { nonce } = await api.oidcNonce();
      try {
        const idToken = await social.getIdToken(provider, nonce);
        return await exchange(idToken, nonce);
      } catch (error) {
        if (error instanceof SocialSignInCancelled) return null;
        throw error;
      }
    };

    return {
      status,
      account,
      scope,
      providers,
      demoAvailable,
      transport,

      async register(input) {
        await api.register(input);
      },
      async verifyEmail(email, code, password) {
        const result = await api.verifyEmail({ email, code, password });
        await manager.adopt(result.tokens);
        signedIn(result);
      },
      async resendVerification(email) {
        await api.resendVerification({ email });
      },
      async signIn(email, password) {
        const result = await api.login({ email, password });
        await manager.adopt(result.tokens);
        signedIn(result);
      },
      async signInWithProvider(provider, acceptedDocuments) {
        // Cancelar la hoja del proveedor resuelve sin cambiar el estado.
        const result = await withSocial(provider, (idToken, nonce) =>
          api.oidcSignIn(provider, { idToken, nonce, acceptedDocuments }),
        );
        if (!result) return;
        await manager.adopt(result.tokens);
        signedIn(result);
      },
      async forgotPassword(email) {
        await api.forgotPassword({ email });
      },
      async resetPassword(email, code, newPassword) {
        await api.resetPassword({ email, code, newPassword });
      },
      async getLegalDocuments() {
        return (await api.legalDocuments()).documents;
      },

      async refreshAccount() {
        if (!accountRef.current) return null;
        const fresh = await api.account();
        applyAccount(fresh);
        return fresh;
      },
      async requestVerificationEmail() {
        requireAccount();
        await api.requestEmailVerification();
      },
      async declareAge(birthDate, confirmsAdult) {
        requireAccount();
        applyAccount(await api.declareAge({ birthDate, confirmsAdult }));
      },
      async updateConsents(decisions) {
        requireAccount();
        applyAccount(await api.updateConsents(decisions));
      },
      async changePassword(currentPassword, newPassword) {
        requireAccount();
        await api.changePassword({ currentPassword, newPassword });
      },
      async listSessions() {
        requireAccount();
        return (await api.sessions()).sessions;
      },
      async revokeSession(sessionId) {
        requireAccount();
        await api.revokeSession(sessionId);
      },
      async revokeOtherSessions() {
        requireAccount();
        await api.revokeOtherSessions();
      },
      async linkProvider(provider) {
        requireAccount();
        const next = await withSocial(provider, (idToken, nonce) =>
          api.linkIdentity(provider, { idToken, nonce }),
        );
        if (next) applyAccount(next);
      },
      async unlinkProvider(provider) {
        requireAccount();
        applyAccount(await api.unlinkIdentity(provider));
      },
      async deleteAccount(password) {
        const current = requireAccount();
        const deleted = await api.deleteAccount(password);
        // Tras borrar en el servidor: se borran los datos locales de ESTE ámbito y los tokens.
        await clearScope({ kind: 'account', accountId: current.id });
        await manager.clear();
        setAccount(null);
        setStatus('signedOut');
        return { storageCleanupPending: deleted.storageCleanupPending === true };
      },
      async signOut() {
        // No borra datos locales: se recuperan al volver a entrar con la misma cuenta.
        const current = accountRef.current;
        if (current) {
          // Antes de revocar: la baja del dispositivo necesita el token de acceso vigente.
          if (transport) await unregisterDevice(transport, current.id);
          await manager.logout();
        } else await manager.clear();
        setAccount(null);
        setStatus('signedOut');
        await setDemoFlag(false);
      },

      async enterDemo() {
        if (!demoAvailable) throw new Error('Demo mode is not available in this build.');
        await setDemoFlag(true);
        setAccount(null);
        setStatus('demo');
      },
      async leaveDemo() {
        await setDemoFlag(false);
        setStatus((current) => (current === 'demo' ? 'signedOut' : current));
      },
    };
  }, [
    status,
    account,
    scope,
    providers,
    demoAvailable,
    api,
    manager,
    social,
    transport,
    signedIn,
    requireAccount,
    setDemoFlag,
  ]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
