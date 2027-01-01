// Proveedor de autenticación (Fase 3). Implementa `AuthContextValue` (ver `authContext.ts`).
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { AppState, Platform } from 'react-native';

import type { AuthProviders, AuthResult } from '@/contracts/api.generated';
import { getEnv } from '@/config/env';
import { createApiTransport, type ApiTransport } from '@/data/api';
import { AuthApi } from '@/data/auth/authApi';
import { isTransientFailure, SessionManager } from '@/data/auth/sessionManager';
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
import { clearDelivered } from '@/push/native';
import { unregisterDevice } from '@/push/registration';

import { AuthContext, type AccountDeletion, type AuthContextValue } from './authContext';

/** Reintento periódico mientras no se pueda comprobar la sesión o avisar del cierre. */
export const RETRY_EVERY_MS = 15_000;

const NO_PROVIDERS: AuthProviders = {
  apple: false,
  google: false,
  emailPassword: true,
  phone: false,
  phoneRegions: [],
};

export interface AuthServices {
  api: AuthApi;
  manager: SessionManager;
  social: SocialSignIn;
  /** Transporte autenticado para los repositorios de la cuenta (Fase 4). */
  transport?: ApiTransport;
}

export function createAuthServices(): AuthServices {
  const env = getEnv();
  const http = new HttpClient({ baseUrl: env.apiUrl });
  const manager = new SessionManager(http, createTokenStore());
  const api = new AuthApi(http, (spec) => manager.authorized(spec));
  const transport = createApiTransport(manager, http);
  const social = createSocialSignIn({
    appleEnabled: env.appleSignIn,
    google: env.google,
  });
  return { api, manager, social, transport };
}

/** Combina lo que ofrece el servidor con lo que este cliente sabe hacer. */
export function combineProviders(server: AuthProviders, social: SocialSignIn): AuthProviders {
  return {
    emailPassword: server.emailPassword,
    apple: server.apple && social.supports('apple'),
    google: server.google && social.supports('google'),
    phone: server.phone === true,
    phoneRegions: server.phoneRegions ?? [],
  };
}

export function AuthProvider({
  children,
  services,
}: {
  children: ReactNode;
  /** Inyectable en pruebas; por defecto se crea desde el entorno. */
  services?: AuthServices;
}) {
  const [{ api, manager, social, transport }] = useState<AuthServices>(
    () => services ?? createAuthServices(),
  );

  const [status, setStatus] = useState<AuthStatus>('loading');
  const [account, setAccount] = useState<Account | null>(null);
  const [providers, setProviders] = useState<AuthProviders>(NO_PROVIDERS);
  const [signOutNotice, setSignOutNotice] = useState<AuthContextValue['signOutNotice']>(null);
  const [deletion, setDeletion] = useState<AccountDeletion | null>(null);
  const restoring = useRef(true);
  /** Sube al cambiar la sesión por otra vía: descarta una restauración en vuelo. */
  const attempt = useRef(0);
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

  const signedIn = useCallback((result: AuthResult) => {
    attempt.current += 1;
    setDeletion(null);
    setAccount(result.account);
    setStatus('signedIn');
    setSignOutNotice(null);
  }, []);

  /** Restaura la sesión. Sin respuesta del servidor queda `offline`, nunca «sin sesión». */
  const restoreSession = useCallback(async () => {
    const current = ++attempt.current;
    void loadProviders();
    let restored: AuthResult | null = null;
    let transient = false;
    restoring.current = true;
    try {
      restored = await manager.restore();
    } catch (error) {
      // 401/403 (nativo) los traduce el listener a expired/disabled.
      transient = isTransientFailure(error);
    }
    const pending = await manager.hasPendingLogout();
    if (current !== attempt.current) return;
    restoring.current = false;
    if (pending) setSignOutNotice('retrying');
    if (restored) signedIn(restored);
    else if (transient) setStatus('offline');
    else {
      setStatus((now) => (now === 'loading' || now === 'offline' ? 'signedOut' : now));
    }
  }, [manager, loadProviders, signedIn]);

  // Arranque: limpieza de claves antiguas, restauración y proveedores (sin bloquearse por la red).
  useEffect(() => {
    const offEnded = manager.onSessionEnded((reason) => {
      // En web, un 401 al restaurar solo significa «no hay cookie»: lo resuelve el arranque.
      if (restoring.current && manager.usesCookie) return;
      setAccount(null);
      setStatus(reason === 'disabled' ? 'disabled' : 'expired');
    });
    const offRefreshed = manager.onRefreshed((result) => setAccount(result.account));
    void purgeLegacyUnscopedKeys().then(restoreSession);
    const attempts = attempt;
    return () => {
      attempts.current += 1;
      offEnded();
      offRefreshed();
    };
  }, [manager, restoreSession]);

  // Sin conexión (o con un cierre sin confirmar): se reintenta al volver la red, al volver a primer
  // plano y cada cierto tiempo.
  const retryNeeded = status === 'offline' || signOutNotice === 'retrying';
  useEffect(() => {
    if (!retryNeeded) return;
    let busy = false;
    const retry = () => {
      if (busy) return;
      busy = true;
      const task =
        status === 'offline'
          ? restoreSession()
          : manager.flushPendingLogout().then((done) => {
              if (done) setSignOutNotice(null);
            });
      void task.finally(() => {
        busy = false;
      });
    };
    const timer = setInterval(retry, RETRY_EVERY_MS);
    const appState = AppState.addEventListener('change', (next) => {
      if (next === 'active') retry();
    });
    const web = Platform.OS === 'web' && typeof window !== 'undefined' && window.addEventListener;
    if (web) window.addEventListener('online', retry);
    return () => {
      clearInterval(timer);
      appState.remove();
      if (web) window.removeEventListener('online', retry);
    };
  }, [retryNeeded, status, manager, restoreSession]);

  // Al quedar sin sesión se vuelven a pedir los proveedores si el arranque no pudo.
  useEffect(() => {
    if ((status === 'signedOut' || status === 'expired') && !providersLoaded.current) {
      void loadProviders();
    }
  }, [status, loadProviders]);

  const accountId = account?.id ?? null;
  const scope = useMemo<StorageScope | null>(() => {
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
      transport,
      signOutNotice,
      retrySession: restoreSession,

      async register(input) {
        await api.register(input);
      },
      async verifyEmail(email, code, password) {
        await manager.settlePendingLogout();
        const result = await api.verifyEmail({ email, code, password });
        await manager.adopt(result.tokens);
        signedIn(result);
      },
      async resendVerification(email) {
        await api.resendVerification({ email });
      },
      async signIn(email, password) {
        await manager.settlePendingLogout();
        const result = await api.login({ email, password });
        await manager.adopt(result.tokens);
        signedIn(result);
      },
      async signInWithProvider(provider, acceptedDocuments) {
        // Cancelar la hoja del proveedor resuelve sin cambiar el estado.
        await manager.settlePendingLogout();
        const result = await withSocial(provider, (idToken, nonce) =>
          api.oidcSignIn(provider, { idToken, nonce, acceptedDocuments }),
        );
        if (!result) return;
        await manager.adopt(result.tokens);
        signedIn(result);
      },
      async requestPhoneCode(phone, region) {
        return api.requestPhoneCode({ phone, region });
      },
      async verifyPhone(input) {
        await manager.settlePendingLogout();
        const result = await api.verifyPhone(input);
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

      async getContacts() {
        return api.contacts();
      },
      async getDeletionStatus(receiptToken) {
        return (await api.deletionStatus(receiptToken)).status;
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
      async requestLinkPhoneCode(phone, region) {
        requireAccount();
        return api.requestLinkPhoneCode({ phone, region });
      },
      async linkPhone(phone, region, code) {
        requireAccount();
        applyAccount(await api.linkPhone({ phone, region, code }));
      },
      async unlinkPhone() {
        requireAccount();
        applyAccount(await api.unlinkPhone());
      },
      async requestAddEmailCode(email) {
        requireAccount();
        await api.requestAddEmailCode({ email });
      },
      async addEmail(email, code, password) {
        requireAccount();
        applyAccount(await api.addEmail({ email, code, password }));
      },
      async removePassword(currentPassword) {
        requireAccount();
        applyAccount(await api.removePassword({ currentPassword }));
      },
      async setPassword(newPassword) {
        requireAccount();
        applyAccount(await api.setPassword({ newPassword }));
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
        // Los avisos ya entregados de la cuenta borrada no deben quedar en la bandeja.
        void clearDelivered();
        const pending = deleted.storageCleanupPending === true;
        setDeletion({ storageCleanupPending: pending, receiptToken: deleted.receiptToken });
        setAccount(null);
        setStatus('signedOut');
        return { storageCleanupPending: pending };
      },
      deletion,
      clearDeletion() {
        setDeletion(null);
      },
      async getConsentHistory(cursor) {
        requireAccount();
        return api.consentHistory(cursor);
      },
      async exportData(password) {
        requireAccount();
        return api.exportData(password);
      },
      async signOut() {
        // Si el servidor confirma, los datos locales se conservan para volver a entrar.
        const current = accountRef.current;
        attempt.current += 1;
        restoring.current = false;
        let confirmed = true;
        if (current) {
          // Antes que nada: una recarga a mitad del cierre no debe volver a entrar.
          await manager.beginLogout();
          // Antes de revocar: la baja del dispositivo necesita el token de acceso vigente.
          if (transport) await unregisterDevice(transport, current.id);
          confirmed = (await manager.logout()).serverConfirmed;
          // Web sin confirmar (¿equipo compartido?): tampoco quedan datos locales de la cuenta.
          if (!confirmed && manager.usesCookie) {
            await clearScope({ kind: 'account', accountId: current.id });
          }
        } else if (status === 'offline') {
          confirmed = (await manager.logout()).serverConfirmed;
        } else await manager.clear();
        setAccount(null);
        setStatus('signedOut');
        setSignOutNotice(confirmed ? null : manager.usesCookie ? 'retrying' : 'unconfirmed');
      },
    };
  }, [
    status,
    account,
    scope,
    providers,
    api,
    manager,
    social,
    transport,
    signedIn,
    requireAccount,
    signOutNotice,
    restoreSession,
    deletion,
  ]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
