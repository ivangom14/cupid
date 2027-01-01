import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { render } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { DataSourceProvider } from '@/data/DataSourceProvider';
import { createMockRepositories } from '@/data/mock';
import { FIXTURE_SCOPE } from '@/data/mock/scope';
import type { Repositories } from '@/data/repositories';
import { scopedKey } from '@/data/storageScope';
import type { AuthProviders } from '@/contracts/api.generated';
import type { Role } from '@/domain';
import { account } from '@/features/auth/testSupport';
import { AuthContext, type AuthContextValue } from '@/session/authContext';
import {
  ONBOARDING_STORAGE_KEY,
  ROLES_STORAGE_KEY,
  SessionProvider,
} from '@/session/SessionProvider';

const noop = () => Promise.resolve();
const PROVIDERS: AuthProviders = { apple: false, google: false, emailPassword: true };

/**
 * Valor falso de `useAuth()`: sesión iniciada en el ámbito de la cuenta ficticia de las pruebas
 * (`FIXTURE_SCOPE`). Sobrescribible con `options.auth`.
 */
export function fakeAuth(overrides: Partial<AuthContextValue> = {}): AuthContextValue {
  return {
    status: 'signedIn',
    // Sin fecha declarada: las pruebas que la necesitan la pasan en `options.auth.account`.
    account: account({ id: FIXTURE_SCOPE.accountId, birthDate: null }),
    scope: FIXTURE_SCOPE,
    providers: PROVIDERS,
    register: noop,
    verifyEmail: noop,
    resendVerification: noop,
    signIn: noop,
    signInWithProvider: noop,
    requestPhoneCode: () => Promise.resolve({ resendAfterSeconds: 30, expiresInSeconds: 600 }),
    verifyPhone: noop,
    requestLinkPhoneCode: () => Promise.resolve({ resendAfterSeconds: 30, expiresInSeconds: 600 }),
    linkPhone: noop,
    unlinkPhone: noop,
    requestAddEmailCode: noop,
    addEmail: noop,
    removePassword: noop,
    setPassword: noop,
    forgotPassword: noop,
    resetPassword: noop,
    getLegalDocuments: () => Promise.resolve([]),
    refreshAccount: () => Promise.resolve(null),
    requestVerificationEmail: noop,
    declareAge: noop,
    updateConsents: noop,
    changePassword: noop,
    listSessions: () => Promise.resolve([]),
    revokeSession: noop,
    revokeOtherSessions: noop,
    linkProvider: noop,
    unlinkProvider: noop,
    deleteAccount: () => Promise.resolve({ storageCleanupPending: false }),
    signOut: noop,
    getContacts: () =>
      Promise.resolve({
        safetyEmail: null,
        privacyEmail: null,
        childSafetyEmail: null,
        supportUrl: null,
      }),
    getDeletionStatus: () => Promise.resolve('completed' as const),
    getConsentHistory: () => Promise.resolve({ items: [], nextCursor: null }),
    exportData: () => Promise.resolve({ generatedAt: '2026-12-31T10:00:00Z', sections: {} }),
    ...overrides,
  };
}

interface Options {
  /** Valor de `useAuth()` (por defecto, sesión iniciada en `FIXTURE_SCOPE`). El `scope` se propaga a datos y sesión. */
  auth?: Partial<AuthContextValue>;
  roles?: Role[];
  repositories?: Repositories;
  /** Marca la bienvenida como vista antes de renderizar. */
  onboardingSeen?: boolean;
  /** Claves locales del ámbito (sin el prefijo `cupii.scope.<…>.`) guardadas antes de renderizar. */
  storage?: Record<string, string>;
}

export async function renderWithProviders(ui: ReactElement, options: Options = {}) {
  const auth = fakeAuth(options.auth);
  await AsyncStorage.clear();
  const seed = (key: string, value: string) =>
    auth.scope ? AsyncStorage.setItem(scopedKey(auth.scope, key), value) : Promise.resolve();
  if (options.roles) await seed(ROLES_STORAGE_KEY, JSON.stringify(options.roles));
  if (options.onboardingSeen) await seed(ONBOARDING_STORAGE_KEY, 'true');
  for (const [key, value] of Object.entries(options.storage ?? {})) await seed(key, value);
  const repositories = options.repositories ?? createMockRepositories({ latencyMs: 0 });
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: Infinity },
      mutations: { retry: false, gcTime: Infinity },
    },
  });
  return render(
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider
        initialMetrics={{
          frame: { x: 0, y: 0, width: 390, height: 844 },
          insets: { top: 0, left: 0, right: 0, bottom: 0 },
        }}
      >
        <QueryClientProvider client={queryClient}>
          <AuthContext.Provider value={auth}>
            <DataSourceProvider repositories={repositories} scope={auth.scope}>
              <SessionProvider scope={auth.scope}>{ui}</SessionProvider>
            </DataSourceProvider>
          </AuthContext.Provider>
        </QueryClientProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>,
  );
}
