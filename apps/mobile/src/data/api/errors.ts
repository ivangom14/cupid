// Traducción de errores de la API (`AuthError`) a errores tipados del perfil.
import { AssignmentError, type AssignmentFailureCode } from '@/domain/assignments';
import { AuthError } from '@/domain/auth/types';
import { ChatError, type ChatFailureCode } from '@/domain/chat';
import { ConnectionsError, type ConnectionFailureCode } from '@/domain/connections';
import { SafetyError, type SafetyFailureCode } from '@/domain/safety';
import {
  ConnectionError,
  ConsentRequiredError,
  PhotoOperationError,
  ProfileValidationError,
  VersionConflictError,
  type PhotoFailureCode,
} from '@/domain/profile';

const PHOTO_CODES: readonly PhotoFailureCode[] = [
  'photo_limit_reached',
  'file_too_large',
  'unsupported_media_type',
  'upload_not_pending',
  'rate_limited',
  'not_found',
  'invalid_image',
  'too_small',
  'dimensions_too_large',
  'invalid_aspect',
  'invalid_crop',
];

export function translateError(error: unknown): unknown {
  if (!(error instanceof AuthError)) return error;
  const f = error.failure;
  if (f.kind !== 'api') return new ConnectionError(f.kind);
  if (f.status === 409 && f.code === ('version_conflict' as typeof f.code)) {
    return new VersionConflictError(f.currentVersion ?? null);
  }
  if (f.status === 403 && f.code === ('consent_required' as typeof f.code)) {
    return new ConsentRequiredError();
  }
  if (f.status === 422 && (f.code as string) === 'profile_text_not_allowed') {
    // Enlaces y correos en textos públicos (Fase 8): error en el campo concreto.
    return new ProfileValidationError([{ field: f.field ?? '', code: 'invalid_format' }]);
  }
  if (f.status === 422) return new ProfileValidationError(f.errors ?? []);
  return error;
}

/** Igual que `translateError`, pero para operaciones de fotos (códigos propios y 413/415). */
export function translatePhotoError(error: unknown): unknown {
  if (!(error instanceof AuthError)) return error;
  const f = error.failure;
  if (f.kind !== 'api') return new ConnectionError(f.kind);
  if (f.status === 413) return new PhotoOperationError('file_too_large');
  if (f.status === 415) return new PhotoOperationError('unsupported_media_type');
  if (f.status === 429) return new PhotoOperationError('rate_limited');
  if (f.status === 422) {
    const code = f.errors
      ?.map((e) => e.code as string)
      .find((c): c is PhotoFailureCode => (PHOTO_CODES as readonly string[]).includes(c));
    return new PhotoOperationError(code ?? 'invalid_image');
  }
  const named = PHOTO_CODES.find((c) => c === (f.code as string));
  if (named) return new PhotoOperationError(named);
  if (f.status === 404) return new PhotoOperationError('not_found');
  return error;
}

const ASSIGNMENT_CODES: readonly AssignmentFailureCode[] = [
  'cupid_role_required',
  'assignment_not_found',
  'assignment_expired',
  'assignment_unavailable',
  'rate_limited',
  'evaluation_conflict',
  'operation_id_reused',
  'operation_not_found',
  'daily_limit_reached',
  'capability_restricted',
];

/** Errores de `/cupid/*`: por `code` (o 429 sin código); red/timeout ⇒ `ConnectionError`. */
export function translateAssignmentError(error: unknown): unknown {
  if (!(error instanceof AuthError)) return error;
  const f = error.failure;
  if (f.kind !== 'api') return new ConnectionError(f.kind);
  const code = ASSIGNMENT_CODES.find((c) => c === (f.code as string));
  if (code) return new AssignmentError(code, f.retryAfterSeconds ?? null);
  if (f.status === 429) return new AssignmentError('rate_limited', f.retryAfterSeconds ?? null);
  return error;
}

/**
 * Igual que `translateAssignmentError` para las evaluaciones: además, un 410 sin código conocido es
 * «no disponible» y un 5xx (o 408) es recuperable (`ConnectionError`), de modo que quien reintenta
 * solo tiene que distinguir `ConnectionError` del resto.
 */
export function translateEvaluationError(error: unknown): unknown {
  const translated = translateAssignmentError(error);
  if (!(translated instanceof AuthError)) return translated;
  const f = translated.failure;
  if (f.kind !== 'api') return translated;
  // La suspensión la gestiona la pantalla de cuenta suspendida, no un «sin rol de Cupido».
  if ((f.code as string) === 'account_suspended') return translated;
  if (f.status === 410) return new AssignmentError('assignment_unavailable');
  if (f.status === 404) return new AssignmentError('assignment_not_found');
  if (f.status === 403) return new AssignmentError('cupid_role_required');
  if (f.status >= 500 || f.status === 408) return new ConnectionError('unavailable');
  return translated;
}

const CONNECTION_CODES: readonly ConnectionFailureCode[] = [
  'recommendation_not_found',
  'recommendation_expired',
  'recommendation_unavailable',
  'decision_conflict',
  'undo_not_allowed',
  'already_matched',
  'operation_id_reused',
  'operation_not_found',
  'match_not_found',
  'seeking_required',
  'cupid_role_required',
  'rate_limited',
];

/**
 * Errores de `/recommendations`, `/matches`, `/connections` y `/cupid/impact` (Fase 7): por `code`
 * (o 429 sin código); 410 sin código ⇒ no disponible; 5xx/408/red ⇒ `ConnectionError` (recuperable,
 * lo único que se reintenta solo).
 */
export function translateConnectionsError(error: unknown): unknown {
  if (!(error instanceof AuthError)) return error;
  const f = error.failure;
  if (f.kind !== 'api') return new ConnectionError(f.kind);
  const code = CONNECTION_CODES.find((c) => c === (f.code as string));
  if (code) return new ConnectionsError(code, f.retryAfterSeconds ?? null, f.matchId ?? null);
  if (f.status === 429) return new ConnectionsError('rate_limited', f.retryAfterSeconds ?? null);
  if (f.status === 410) return new ConnectionsError('recommendation_unavailable');
  if (f.status >= 500 || f.status === 408) return new ConnectionError('unavailable');
  return error;
}

const SAFETY_CODES: readonly SafetyFailureCode[] = [
  'target_not_found',
  'block_not_found',
  'cannot_block_self',
  'account_suspended',
  'capability_restricted',
  'rate_limited',
  'invalid_report_category',
  'appeal_exists',
  'measure_not_found',
  'measure_not_applicable',
];

/** `true` si el error es el rechazo de una cuenta suspendida (403 `account_suspended`). */
export function isSuspendedError(error: unknown): boolean {
  return (
    error instanceof AuthError &&
    error.failure.kind === 'api' &&
    error.failure.status === 403 &&
    (error.failure.code as string) === 'account_suspended'
  );
}

/**
 * Errores de `/safety/*`, `/reports*` y `/me/measures*` (Fase 8): por `code`; 410 ⇒ la medida ya no
 * aplica; 404 ⇒ no encontrado; 422 ⇒ solicitud no válida; 5xx/408/red ⇒ `ConnectionError`
 * (recuperable). Nunca lleva el texto del servidor.
 */
export function translateSafetyError(error: unknown): unknown {
  if (!(error instanceof AuthError)) return error;
  const f = error.failure;
  if (f.kind !== 'api') return new ConnectionError(f.kind);
  const code = SAFETY_CODES.find((c) => c === (f.code as string));
  if (code) return new SafetyError(code, f.retryAfterSeconds ?? null);
  if (f.status === 429) return new SafetyError('rate_limited', f.retryAfterSeconds ?? null);
  if (f.status === 410) return new SafetyError('measure_not_applicable');
  if (f.status === 404) return new SafetyError('target_not_found');
  if (f.status === 422) return new SafetyError('invalid_request');
  if (f.status >= 500 || f.status === 408) return new ConnectionError('unavailable');
  return error;
}

const CHAT_CODES: readonly ChatFailureCode[] = [
  'conversation_not_found',
  'conversation_unavailable',
  'message_empty',
  'message_too_long',
  'client_message_id_reused',
  'rate_limited',
  'validation_failed',
];

/**
 * Errores de `/conversations/*` (Fase 9): por `code`; 404 ⇒ no encontrada; 410 ⇒ no disponible (sin
 * motivo); 429 ⇒ límite; 5xx/408/red ⇒ `ConnectionError` (recuperable). Nunca lleva el texto del
 * servidor ni el del mensaje. Los 403 de suspensión/restricción pasan tal cual (el transporte avisa).
 */
export function translateChatError(error: unknown): unknown {
  if (!(error instanceof AuthError)) return error;
  const f = error.failure;
  if (f.kind !== 'api') return new ConnectionError(f.kind);
  const code = CHAT_CODES.find((c) => c === (f.code as string));
  if (code) return new ChatError(code, f.retryAfterSeconds ?? null);
  if (f.status === 429) return new ChatError('rate_limited', f.retryAfterSeconds ?? null);
  if (f.status === 410) return new ChatError('conversation_unavailable');
  if (f.status === 404) return new ChatError('conversation_not_found');
  if (f.status === 422) return new ChatError('validation_failed');
  if (f.status >= 500 || f.status === 408) return new ConnectionError('unavailable');
  return error;
}
