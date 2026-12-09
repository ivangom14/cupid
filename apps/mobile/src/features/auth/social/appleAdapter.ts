import * as AppleAuthentication from 'expo-apple-authentication';

import { AuthError } from '@/domain/auth/types';

import { SocialSignInCancelled } from './types';

/**
 * Apple Sign In nativo (solo iOS). El nonce del servidor se pasa TAL CUAL: Apple lo incluye (hash
 * SHA-256) en el ID token y el servidor lo valida. No se piden nombre ni correo adicionales.
 */
export async function getAppleIdToken(nonce: string): Promise<string> {
  try {
    const credential = await AppleAuthentication.signInAsync({
      requestedScopes: [AppleAuthentication.AppleAuthenticationScope.EMAIL],
      nonce,
    });
    if (!credential.identityToken) {
      throw new AuthError({ kind: 'api', status: 401, code: 'invalid_provider_token' });
    }
    return credential.identityToken;
  } catch (error) {
    if (error instanceof AuthError) throw error;
    if ((error as { code?: string } | null)?.code === 'ERR_REQUEST_CANCELED') {
      throw new SocialSignInCancelled();
    }
    throw new AuthError({ kind: 'api', status: 401, code: 'invalid_provider_token' });
  }
}
