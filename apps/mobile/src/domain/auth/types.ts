// Contrato del estado de identidad en la app (Fase 3). Escrito por el orquestador: B y C lo
// comparten. Los tipos de la API vienen SIEMPRE de los generados (no se duplican).
import type {
  Account,
  AccountRequirement,
  AuthErrorCode,
  AuthProvider,
  ConsentKind,
  FieldError,
  LegalDocument,
} from '@/contracts/api.generated';

export type {
  Account,
  AccountRequirement,
  AuthErrorCode,
  AuthProvider,
  ConsentKind,
  LegalDocument,
};

/**
 * Estado global de autenticación.
 * - `loading`: restaurando la sesión guardada (al arrancar).
 * - `signedOut`: sin sesión (nunca la hubo o se cerró).
 * - `expired`: había sesión pero el servidor ya no la acepta (caducada/revocada/reutilizada).
 * - `disabled`: la cuenta está deshabilitada.
 * - `signedIn`: sesión válida; `account.requirements` dice qué falta (verificar, edad, documentos).
 * - `demo`: modo demostración local sin cuenta (solo fuera de producción; nunca toca la API).
 */
export type AuthStatus =
  | 'loading'
  /** No se ha podido comprobar la sesión (sin red o API caída): no es lo mismo que sin sesión. */
  | 'offline'
  | 'signedOut'
  | 'expired'
  | 'disabled'
  | 'signedIn'
  | 'demo';

/** Espacio de almacenamiento local aislado: id de la cuenta o `demo`. */
export type StorageScope = { kind: 'account'; accountId: string } | { kind: 'demo' };

/** Errores normalizados que las pantallas traducen a texto (nunca muestran `detail`). */
export type AuthFailure =
  | {
      kind: 'api';
      status: number;
      code: AuthErrorCode | 'unknown';
      retryAfterSeconds?: number;
      /** 422 de `/me/*` (Fase 4): errores por campo. */
      errors?: FieldError[];
      /** 409 `version_conflict` (Fase 4): versión actual en el servidor. */
      currentVersion?: number;
      /** 409 `already_matched` (Fase 7): el match que ya existe. */
      matchId?: string;
      /** 422 `profile_text_not_allowed` (Fase 8): campo del texto rechazado. */
      field?: string;
    }
  | { kind: 'network' }
  | { kind: 'timeout' }
  | { kind: 'unavailable' };

export class AuthError extends Error {
  readonly failure: AuthFailure;
  constructor(failure: AuthFailure) {
    super(failure.kind === 'api' ? `auth:${failure.code}` : `auth:${failure.kind}`);
    this.name = 'AuthError';
    this.failure = failure;
  }
}

/** Ruta lógica a la que debe ir la persona según su estado (la resuelve `resolveAuthRoute`). */
export type AuthRoute =
  | 'loading'
  | 'offline' // sesión sin comprobar: reintentar
  | 'landing' // sin sesión: pantalla de acceso
  | 'sessionExpired'
  | 'accountDisabled'
  | 'verifyEmail'
  | 'requirements' // edad y/o documentos pendientes
  | 'app'; // acceso completo → el flujo existente (modo, asistente, tutorial, pestañas)
