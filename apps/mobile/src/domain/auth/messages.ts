import { AuthError, type AuthErrorCode, type AuthFailure } from './types';

/** Texto de espera legible: «1 minuto», «45 segundos». */
export function waitText(seconds: number | undefined): string {
  if (!seconds || seconds <= 0) return 'unos minutos';
  if (seconds < 60) return `${Math.ceil(seconds)} segundos`;
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) return minutes === 1 ? '1 minuto' : `${minutes} minutos`;
  const hours = Math.ceil(minutes / 60);
  return hours === 1 ? '1 hora' : `${hours} horas`;
}

export const GENERIC_ERROR = 'Ha ocurrido un error. Inténtalo de nuevo.';

const NO_MERGE = 'Inicia sesión con él para gestionarlo; no unimos cuentas automáticamente.';

const CODE_MESSAGES: Record<AuthErrorCode, string> = {
  invalid_request: 'Revisa los datos e inténtalo de nuevo.',
  email_invalid: 'Revisa el correo: no parece una dirección válida.',
  email_reserved: 'Esta dirección no se puede usar para crear una cuenta. Prueba con otro correo.',
  password_too_short: 'La contraseña es demasiado corta. Usa al menos 10 caracteres.',
  password_too_long: 'La contraseña es demasiado larga. Usa como máximo 128 caracteres.',
  password_too_common: 'Esa contraseña es demasiado común. Elige otra más difícil de adivinar.',
  password_contains_email: 'La contraseña no puede contener tu correo.',
  documents_required:
    'Para continuar necesitas aceptar las condiciones de uso y el aviso de privacidad.',
  document_version_outdated:
    'Los documentos han cambiado. Vuelve a abrir esta pantalla para ver la versión actual.',
  invalid_credentials: 'El correo o la contraseña no son correctos.',
  invalid_code: 'El código no es válido o ha caducado. Pide uno nuevo.',
  invalid_or_expired_code: 'El código no es válido o ha caducado. Pide uno nuevo.',
  account_disabled: 'Esta cuenta está deshabilitada.',
  account_requirements_pending: 'Antes de continuar tienes que completar unos pasos pendientes.',
  not_authenticated: 'Tu sesión ya no es válida. Vuelve a iniciar sesión.',
  token_expired: 'Tu sesión ha caducado. Vuelve a iniciar sesión.',
  session_expired: 'Tu sesión ha caducado. Vuelve a iniciar sesión.',
  session_revoked: 'Tu sesión se ha cerrado. Vuelve a iniciar sesión.',
  invalid_refresh_token: 'Tu sesión ya no es válida. Vuelve a iniciar sesión.',
  refresh_conflict: 'No hemos podido renovar tu sesión. Inténtalo de nuevo.',
  csrf_check_failed: 'No hemos podido comprobar tu sesión. Recarga la página e inténtalo de nuevo.',
  rate_limited: 'Demasiados intentos. Espera un poco e inténtalo de nuevo.',
  provider_disabled: 'Este método de acceso no está disponible ahora.',
  invalid_provider_token:
    'No hemos podido confirmar tu identidad con ese proveedor. Inténtalo de nuevo.',
  link_required:
    'Ya existe una cuenta con ese correo. Inicia sesión con tu correo y contraseña, y vincula ese método desde Cuenta y seguridad.',
  identity_in_use: `Ese método de acceso ya está asociado a otra cuenta de cupii. ${NO_MERGE}`,
  phone_invalid: 'Revisa el número: no parece un móvil válido.',
  phone_not_supported: 'Todavía no podemos enviar códigos a números de ese país.',
  phone_in_use: `Ese número ya está asociado a otra cuenta de cupii. ${NO_MERGE}`,
  email_in_use: `Ese correo ya está asociado a otra cuenta de cupii. ${NO_MERGE}`,
  email_already_set: 'Tu cuenta ya tiene un correo verificado.',
  password_required: 'Elige una contraseña para entrar con tu correo.',
  last_sign_in_method: 'No puedes quitar tu único método de acceso.',
  no_password_credential: 'Tu cuenta no usa contraseña.',
  reauthentication_required: 'Por seguridad, cierra sesión, vuelve a entrar y repite la operación.',
  birth_date_invalid: 'Esa fecha de nacimiento no es válida.',
  birth_date_in_future: 'La fecha de nacimiento no puede ser futura.',
  underage: 'cupii es solo para mayores de 18 años.',
  age_declaration_locked: 'La declaración de edad de esta cuenta está bloqueada.',
  adult_confirmation_required: 'Confirma que eres mayor de 18 años para continuar.',
  birth_date_locked:
    'Tu fecha de nacimiento ya está declarada y no se puede cambiar desde la app. Escríbenos si hay un error.',
  consent_required_for_service:
    'Ese documento es necesario para usar cupii. Para retirarlo tendrías que eliminar tu cuenta.',
  not_found: 'No hemos encontrado lo que buscabas. Puede que ya no exista.',
  email_not_verified: 'Tu correo aún no está verificado. Revisa tu bandeja: te enviamos un código.',
};

/** Fallo normalizado → texto en español, sin detalles técnicos. */
export function failureMessage(failure: AuthFailure): string {
  switch (failure.kind) {
    case 'network':
      return 'No hay conexión. Comprueba tu red e inténtalo de nuevo.';
    case 'timeout':
      return 'El servidor tarda demasiado en responder. Inténtalo de nuevo.';
    case 'unavailable':
      return 'El servicio no está disponible ahora mismo. Inténtalo de nuevo en unos minutos.';
    case 'api':
      if (failure.code === 'rate_limited') {
        return `Demasiados intentos. Vuelve a probar en ${waitText(failure.retryAfterSeconds)}.`;
      }
      if (failure.code === 'unknown') {
        return failure.status >= 500
          ? 'El servicio no está disponible ahora mismo. Inténtalo de nuevo en unos minutos.'
          : GENERIC_ERROR;
      }
      return CODE_MESSAGES[failure.code] ?? GENERIC_ERROR;
  }
}

/** Cualquier error capturado → texto. Lo que no sea `AuthError` nunca se muestra tal cual. */
export function errorMessage(error: unknown): string {
  return error instanceof AuthError ? failureMessage(error.failure) : GENERIC_ERROR;
}

/** Código de la API de un error, si lo es. */
export function errorCode(error: unknown): AuthErrorCode | 'unknown' | null {
  return error instanceof AuthError && error.failure.kind === 'api' ? error.failure.code : null;
}
