// Almacén del token de renovación. Nativo: SecureStore (Keychain/Keystore). Web: nada persistente
// (la cookie HttpOnly la gestiona el navegador). El token de acceso vive solo en memoria
// (`SessionManager`).
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

export const REFRESH_TOKEN_KEY = 'cupii.auth.refresh.v1';

export interface TokenStore {
  /** true si el refresh viaja en una cookie gestionada por el navegador. */
  readonly usesCookie: boolean;
  getRefreshToken(): Promise<string | null>;
  setRefreshToken(token: string): Promise<void>;
  clear(): Promise<void>;
}

export function createSecureTokenStore(): TokenStore {
  return {
    usesCookie: false,
    async getRefreshToken() {
      try {
        return await SecureStore.getItemAsync(REFRESH_TOKEN_KEY);
      } catch {
        return null;
      }
    },
    async setRefreshToken(token) {
      await SecureStore.setItemAsync(REFRESH_TOKEN_KEY, token, {
        keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY,
      });
    },
    async clear() {
      try {
        await SecureStore.deleteItemAsync(REFRESH_TOKEN_KEY);
      } catch {
        // best-effort
      }
    },
  };
}

export function createCookieTokenStore(): TokenStore {
  return {
    usesCookie: true,
    getRefreshToken: () => Promise.resolve(null),
    setRefreshToken: () => Promise.resolve(),
    clear: () => Promise.resolve(),
  };
}

/** Marca (sin secretos) de «cerré sesión pero el servidor aún no lo sabe» (solo web, cookie). */
export const LOGOUT_PENDING_KEY = 'cupii.auth.logout-pending.v1';

export interface PendingLogoutStore {
  get(): Promise<boolean>;
  set(): Promise<void>;
  clear(): Promise<void>;
}

export function createPendingLogoutStore(): PendingLogoutStore {
  // La copia en memoria cubre un almacenamiento del navegador bloqueado o lleno.
  let memory: boolean | null = null;
  return {
    async get() {
      if (memory !== null) return memory;
      try {
        return (await AsyncStorage.getItem(LOGOUT_PENDING_KEY)) === 'true';
      } catch {
        return false;
      }
    },
    async set() {
      memory = true;
      try {
        await AsyncStorage.setItem(LOGOUT_PENDING_KEY, 'true');
        memory = null;
      } catch {
        // Queda la copia en memoria.
      }
    },
    async clear() {
      memory = null;
      try {
        await AsyncStorage.removeItem(LOGOUT_PENDING_KEY);
      } catch {
        memory = false;
      }
    },
  };
}

export function createTokenStore(platform: string = Platform.OS): TokenStore {
  return platform === 'web' ? createCookieTokenStore() : createSecureTokenStore();
}
