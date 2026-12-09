import { AuthError } from '@/domain/auth/types';

/**
 * Google: NO configurado en la Fase 3 (no hay adaptador nativo en Expo Go).
 *
 * Para integrarlo: crear una development build y añadir `@react-native-google-signin/google-signin`
 * (config plugin con los client IDs de iOS/Android). Entonces:
 *   1. `GoogleSignin.configure({ webClientId, iosClientId })`.
 *   2. Llamar a `GoogleSignin.signIn()` pasando el `nonce` del servidor (`/auth/oidc/nonce`) y
 *      devolver `idToken` (cancelación → `SocialSignInCancelled`).
 *   3. Hacer que `supports('google')` devuelva true y declarar los mismos client IDs en la API
 *      (`GOOGLE_CLIENT_IDS`) para que `/auth/providers` lo anuncie.
 */
export function getGoogleIdToken(_nonce: string): Promise<string> {
  return Promise.reject(new AuthError({ kind: 'api', status: 404, code: 'provider_disabled' }));
}
