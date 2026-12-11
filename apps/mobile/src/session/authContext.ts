// Contrato del contexto de autenticación (Fase 3). Escrito por el orquestador.
// Implementación: `AuthProvider.tsx` (subagente C). Consumo: pantallas (subagente B).
import { createContext, useContext } from 'react';

import type { ApiTransport } from '@/data/api';
import type { Account, AuthProvider, AuthStatus, StorageScope } from '@/domain/auth/types';
import type {
  AuthProviders,
  ConsentDecision,
  DocumentAcceptance,
  LegalDocument,
  SessionInfo,
} from '@/contracts/api.generated';

export interface AuthContextValue {
  status: AuthStatus;
  /** Cuenta autenticada (solo en `signedIn`). */
  account: Account | null;
  /** Ámbito del almacenamiento local (null mientras `loading` o sin sesión). */
  scope: StorageScope | null;
  /** Métodos disponibles en el servidor y configurados en este cliente (Apple solo iOS). */
  providers: AuthProviders;
  /** true si el modo demostración está permitido (nunca en producción). */
  demoAvailable: boolean;
  /** Transporte autenticado hacia la API para los repositorios de la cuenta (Fase 4). */
  transport?: ApiTransport;

  // --- flujos públicos (lanzan `AuthError`)
  register(input: {
    email: string;
    password: string;
    acceptedDocuments: DocumentAcceptance[];
  }): Promise<void>;
  verifyEmail(email: string, code: string, password: string): Promise<void>;
  resendVerification(email: string): Promise<void>;
  signIn(email: string, password: string): Promise<void>;
  signInWithProvider(
    provider: AuthProvider,
    acceptedDocuments?: DocumentAcceptance[],
  ): Promise<void>;
  forgotPassword(email: string): Promise<void>;
  resetPassword(email: string, code: string, newPassword: string): Promise<void>;
  getLegalDocuments(): Promise<LegalDocument[]>;

  // --- cuenta autenticada (lanzan `AuthError`)
  refreshAccount(): Promise<Account | null>;
  requestVerificationEmail(): Promise<void>;
  declareAge(birthDate: string, confirmsAdult: boolean): Promise<void>;
  updateConsents(decisions: ConsentDecision[]): Promise<void>;
  changePassword(currentPassword: string, newPassword: string): Promise<void>;
  listSessions(): Promise<SessionInfo[]>;
  revokeSession(sessionId: string): Promise<void>;
  revokeOtherSessions(): Promise<void>;
  linkProvider(provider: AuthProvider): Promise<void>;
  unlinkProvider(provider: AuthProvider): Promise<void>;
  /**
   * Elimina la cuenta en el servidor y borra los datos locales de ese ámbito. `storageCleanupPending`:
   * las fotos se borran del almacenamiento en unos minutos (aún no han desaparecido).
   */
  deleteAccount(password: string | null): Promise<{ storageCleanupPending: boolean }>;
  /** Revoca la sesión en el servidor (si hay red) y borra los tokens locales. Nunca lanza. */
  signOut(): Promise<void>;

  // --- modo demostración (sin cuenta, local)
  enterDemo(): Promise<void>;
  leaveDemo(): Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}
