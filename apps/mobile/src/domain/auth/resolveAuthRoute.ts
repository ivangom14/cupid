import type { Account, AuthRoute, AuthStatus } from './types';

/**
 * Decide a qué parte de la app va la persona según su estado de autenticación. Función pura.
 * Orden de resolución de requisitos: verificar correo → documentos y edad (misma pantalla).
 * `app` significa acceso completo: después `index` aplica la lógica de modos, asistente y tutorial.
 */
export function resolveAuthRoute(status: AuthStatus, account: Account | null): AuthRoute {
  switch (status) {
    case 'loading':
      return 'loading';
    case 'offline':
      return 'offline';
    case 'signedOut':
      return 'landing';
    case 'expired':
      return 'sessionExpired';
    case 'disabled':
      return 'accountDisabled';
    case 'demo':
      return 'app';
    case 'signedIn': {
      // Sesión sin cuenta cargada: aún no se puede decidir.
      if (!account) return 'loading';
      if (account.status === 'disabled') return 'accountDisabled';
      if (account.status === 'deleted') return 'landing';
      if (account.requirements.includes('verify_email')) return 'verifyEmail';
      if (
        account.requirements.includes('accept_documents') ||
        account.requirements.includes('declare_age')
      ) {
        return 'requirements';
      }
      return 'app';
    }
  }
}
