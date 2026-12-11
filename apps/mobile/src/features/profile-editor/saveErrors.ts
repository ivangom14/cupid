import {
  ConnectionError,
  ConsentRequiredError,
  ProfileValidationError,
  VersionConflictError,
  type FieldError,
} from '@/domain/profile';

export type SaveFailure =
  | { kind: 'validation'; errors: FieldError[] }
  | { kind: 'conflict'; currentVersion: number | null }
  | { kind: 'consent' }
  | { kind: 'connection' }
  | { kind: 'other' };

/** Clasifica el error de guardar el perfil para decidir qué mostrar (nunca el texto del servidor). */
export function classifySaveError(error: unknown): SaveFailure {
  if (error instanceof ProfileValidationError && error.errors.length > 0) {
    return { kind: 'validation', errors: error.errors };
  }
  if (error instanceof VersionConflictError) {
    return { kind: 'conflict', currentVersion: error.currentVersion };
  }
  if (error instanceof ConsentRequiredError) return { kind: 'consent' };
  if (error instanceof ConnectionError) return { kind: 'connection' };
  return { kind: 'other' };
}
