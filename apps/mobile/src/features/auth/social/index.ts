import { Platform } from 'react-native';

import { AuthError, type AuthProvider } from '@/domain/auth/types';

import { getAppleIdToken } from './appleAdapter';
import { getGoogleIdToken, googleSupported, type GoogleClientIds } from './googleAdapter';
import type { SocialSignIn } from './types';

export { SocialSignInCancelled, type SocialSignIn } from './types';
export type { GoogleClientIds } from './googleAdapter';

export interface SocialOptions {
  platform?: string;
  /** `EXPO_PUBLIC_APPLE_SIGN_IN === 'true'` (iOS con la capability «Sign in with Apple»). */
  appleEnabled: boolean;
  /** Client IDs públicos de Google por plataforma (vacío = Google no disponible aquí). */
  google?: GoogleClientIds;
}

export function createSocialSignIn({
  platform = Platform.OS,
  appleEnabled,
  google = {},
}: SocialOptions): SocialSignIn {
  const apple = platform === 'ios' && appleEnabled;
  return {
    supports: (provider) => (provider === 'apple' ? apple : googleSupported(platform, google)),
    getIdToken(provider: AuthProvider, nonce: string) {
      if (provider === 'apple') {
        return apple
          ? getAppleIdToken(nonce)
          : Promise.reject(new AuthError({ kind: 'api', status: 404, code: 'provider_disabled' }));
      }
      return getGoogleIdToken(nonce, google, platform);
    },
  };
}
