import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { CAPABILITY_RESTRICTED_NOTICE, SafetyError } from '@/domain/safety';

export const OFFLINE_TEXT = 'Sin conexión con el servidor. Inténtalo de nuevo.';
export const GENERIC_FAILURE = 'No se pudo completar la acción. Inténtalo de nuevo.';

/** Texto en español de un fallo de seguridad. Genérico: nunca explica por qué ni quién. */
export function describeSafetyFailure(error: unknown): string | null {
  if (error instanceof ScopeDisposedError) return null;
  if (error instanceof ConnectionError) return OFFLINE_TEXT;
  if (error instanceof SafetyError) {
    switch (error.code) {
      case 'rate_limited':
        return 'Vas muy deprisa. Espera unos segundos e inténtalo de nuevo.';
      case 'target_not_found':
        return 'Esta persona ya no está disponible.';
      case 'block_not_found':
        return 'Este bloqueo ya no existe.';
      case 'cannot_block_self':
        return 'No puedes bloquearte a ti misma o a ti mismo.';
      case 'account_suspended':
        return 'Tu cuenta está suspendida. Puedes revisar tus medidas y apelar.';
      case 'capability_restricted':
        return CAPABILITY_RESTRICTED_NOTICE;
      case 'invalid_request':
      case 'invalid_report_category':
        return 'Revisa los datos e inténtalo de nuevo.';
      case 'appeal_exists':
        return 'Ya has enviado una apelación para esta medida.';
      case 'measure_not_applicable':
      case 'measure_not_found':
        return 'Esta medida ya no se puede apelar.';
    }
  }
  return GENERIC_FAILURE;
}
