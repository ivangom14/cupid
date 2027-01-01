// Utilidades de prueba de las pantallas de acceso y cuenta (solo tests).
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { Text } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import type { Account, LegalDocument } from '@/domain/auth';
import { AuthContext, type AuthContextValue } from '@/session/authContext';

export const router = {
  replace: jest.fn(),
  push: jest.fn(),
  back: jest.fn(),
  canGoBack: jest.fn(() => true),
};

/** Mock de `expo-router`: `jest.mock('expo-router', () => require('./testSupport').routerMock)`. */
export const routerMock = {
  useRouter: () => router,
  useLocalSearchParams: () => ({}),
  Redirect: ({ href }: { href: string }) => <Text testID="redirect">{href}</Text>,
};

export const DOCS: LegalDocument[] = [
  {
    kind: 'terms_of_use',
    version: '2026-12-dev',
    required: true,
    provisional: true,
    title: 'Condiciones de uso',
    summary: 'Resumen de las condiciones.',
  },
  {
    kind: 'privacy_notice',
    version: '2026-12-dev',
    required: true,
    provisional: true,
    title: 'Aviso de privacidad',
    summary: 'Resumen de la privacidad.',
  },
  {
    kind: 'adult_declaration',
    version: '2026-12-dev',
    required: true,
    provisional: true,
    title: 'Mayoría de edad',
    summary: 'Declaración.',
  },
  {
    kind: 'sensitive_profile_data',
    version: '2026-12-dev',
    required: false,
    provisional: true,
    title: 'Datos sensibles',
    summary: 'Consentimiento.',
  },
  {
    kind: 'marketing_emails',
    version: '2026-12-dev',
    required: false,
    provisional: true,
    title: 'Novedades',
    summary: 'Correos de novedades.',
  },
];

export function account(overrides: Partial<Account> = {}): Account {
  return {
    id: '11111111-1111-4111-8111-111111111111',
    email: 'ana@example.com',
    emailVerified: true,
    ageStatus: 'declared',
    birthDate: '1995-06-15',
    status: 'active',
    createdAt: '2026-12-01T10:00:00Z',
    requirements: [],
    methods: { password: true, identities: [] },
    consents: [],
    ...overrides,
  };
}

export const CODE_SENT = {
  status: 'sent' as const,
  resendAfterSeconds: 30,
  expiresInSeconds: 600,
};

export const CONTACTS = {
  safetyEmail: null,
  privacyEmail: null,
  childSafetyEmail: null,
  supportUrl: null,
};

const ok = () => jest.fn(() => Promise.resolve());

/** Valor falso de `useAuth()` con todos los métodos como `jest.fn` que resuelven. */
export function authValue(overrides: Partial<AuthContextValue> = {}): AuthContextValue {
  return {
    status: 'signedOut',
    account: null,
    scope: null,
    providers: { apple: false, google: false, emailPassword: true },
    register: ok(),
    verifyEmail: ok(),
    resendVerification: ok(),
    signIn: ok(),
    signInWithProvider: ok(),
    requestPhoneCode: jest.fn(() => Promise.resolve(CODE_SENT)),
    verifyPhone: ok(),
    requestLinkPhoneCode: jest.fn(() => Promise.resolve(CODE_SENT)),
    linkPhone: ok(),
    unlinkPhone: ok(),
    requestAddEmailCode: ok(),
    addEmail: ok(),
    removePassword: ok(),
    setPassword: ok(),
    forgotPassword: ok(),
    resetPassword: ok(),
    getLegalDocuments: jest.fn(() => Promise.resolve(DOCS)),
    refreshAccount: jest.fn(() => Promise.resolve(null)),
    requestVerificationEmail: ok(),
    declareAge: ok(),
    updateConsents: ok(),
    changePassword: ok(),
    listSessions: jest.fn(() => Promise.resolve([])),
    revokeSession: ok(),
    revokeOtherSessions: ok(),
    linkProvider: ok(),
    unlinkProvider: ok(),
    deleteAccount: jest.fn(() => Promise.resolve({ storageCleanupPending: false })),
    signOut: ok(),
    getContacts: jest.fn(() => Promise.resolve(CONTACTS)),
    getDeletionStatus: jest.fn(() => Promise.resolve('completed' as const)),
    getConsentHistory: jest.fn(() => Promise.resolve({ items: [], nextCursor: null })),
    exportData: jest.fn(() =>
      Promise.resolve({ generatedAt: '2026-12-31T10:00:00Z', sections: {} }),
    ),
    ...overrides,
  };
}

export async function renderAuth(ui: ReactElement, overrides: Partial<AuthContextValue> = {}) {
  const auth = authValue(overrides);
  const utils = await render(
    <SafeAreaProvider
      initialMetrics={{
        frame: { x: 0, y: 0, width: 390, height: 844 },
        insets: { top: 0, left: 0, right: 0, bottom: 0 },
      }}
    >
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <AuthContext.Provider value={auth}>{ui}</AuthContext.Provider>
      </QueryClientProvider>
    </SafeAreaProvider>,
  );
  return { auth, ...utils };
}
