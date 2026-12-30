import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { render } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { DataSourceProvider } from '@/data/DataSourceProvider';
import { createMockRepositories } from '@/data/mock';
import type { Repositories } from '@/data/repositories';
import { scopedKey } from '@/data/storageScope';
import type { AuthProviders } from '@/contracts/api.generated';
import type { EvaluationVerdict, Role } from '@/domain';
import { AuthContext, type AuthContextValue } from '@/session/authContext';
import {
  ACTIVITY_STORAGE_KEY,
  ONBOARDING_STORAGE_KEY,
  ROLES_STORAGE_KEY,
  SessionProvider,
} from '@/session/SessionProvider';

const noop = () => Promise.resolve();
const PROVIDERS: AuthProviders = { apple: false, google: false, emailPassword: true };

/** Valor falso de `useAuth()`: modo demo, ámbito demo. Sobrescribible con `options.auth`. */
export function fakeAuth(overrides: Partial<AuthContextValue> = {}): AuthContextValue {
  return {
    status: 'demo',
    account: null,
    scope: { kind: 'demo' },
    providers: PROVIDERS,
    demoAvailable: true,
    register: noop,
    verifyEmail: noop,
    resendVerification: noop,
    signIn: noop,
    signInWithProvider: noop,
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
    enterDemo: noop,
    leaveDemo: noop,
    ...overrides,
  };
}

interface Options {
  /** Valor de `useAuth()` (por defecto demo). El `scope` se propaga a datos y sesión. */
  auth?: Partial<AuthContextValue>;
  roles?: Role[];
  repositories?: Repositories;
  /** Marca la bienvenida como vista antes de renderizar. */
  onboardingSeen?: boolean;
  /** Registro de actividad inicial. `skipped` solo simula datos antiguos de la Fase 1B (se ignoran). */
  activity?: { verdicts?: Record<string, EvaluationVerdict>; skipped?: number };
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
  if (options.activity) {
    const { verdicts = {}, skipped = 0 } = options.activity;
    await seed(ACTIVITY_STORAGE_KEY, JSON.stringify({ verdicts, skipped }));
  }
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
