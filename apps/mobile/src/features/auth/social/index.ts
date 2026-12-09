import { Platform } from 'react-native';

import { AuthError, type AuthProvider } from '@/domain/auth/types';

import { getAppleIdToken } from './appleAdapter';
import { getGoogleIdToken } from './googleAdapter';
import type { SocialSignIn } from './types';

export { SocialSignInCancelled, type SocialSignIn } from './types';

export interface SocialOptions {
  platform?: string;
  /** `EXPO_PUBLIC_APPLE_SIGN_IN === 'true'`. */
  appleEnabled: boolean;
}

export function createSocialSignIn({
  platform = Platform.OS,
  appleEnabled,
}: SocialOptions): SocialSignIn {
  return {
    supports: (provider) => provider === 'apple' && platform === 'ios' && appleEnabled,
    getIdToken(provider: AuthProvider, nonce: string) {
      if (provider === 'apple') {
        return platform === 'ios' && appleEnabled
          ? getAppleIdToken(nonce)
          : Promise.reject(new AuthError({ kind: 'api', status: 404, code: 'provider_disabled' }));
      }
      return getGoogleIdToken(nonce);
    },
  };
}
