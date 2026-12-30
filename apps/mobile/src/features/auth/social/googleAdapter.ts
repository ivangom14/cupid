import * as AuthSession from 'expo-auth-session';
import Constants, { ExecutionEnvironment } from 'expo-constants';
import * as WebBrowser from 'expo-web-browser';
import { Platform } from 'react-native';

import { AuthError } from '@/domain/auth/types';

import { SocialSignInCancelled } from './types';

/**
 * Google con OAuth 2.0 / OpenID Connect (Fase 14). El cliente solo obtiene un ID token ligado al
 * nonce de un solo uso del servidor; la API lo valida (firma JWKS, `iss`, `aud`, `exp`, nonce).
 *
 * - Web: flujo implícito `id_token` con `nonce` en una ventana emergente (client ID «Web»).
 * - iOS/Android: código de autorización con PKCE y el client ID de la plataforma (sin secreto),
 *   redirección al esquema invertido del client ID. Requiere una *development build* (EAS): en
 *   Expo Go Google rechaza la redirección `exp://`, así que el botón no se ofrece allí.
 *
 * Client IDs: `EXPO_PUBLIC_GOOGLE_{WEB,IOS,ANDROID}_CLIENT_ID` (no son secretos) y los MISMOS en la
 * API (`GOOGLE_CLIENT_IDS`), que es quien decide si Google está activo (`/auth/providers`).
 */
export interface GoogleClientIds {
  web?: string;
  ios?: string;
  android?: string;
}

const DISCOVERY: AuthSession.DiscoveryDocument = {
  authorizationEndpoint: 'https://accounts.google.com/o/oauth2/v2/auth',
  tokenEndpoint: 'https://oauth2.googleapis.com/token',
};

WebBrowser.maybeCompleteAuthSession();

function clientIdFor(platform: string, ids: GoogleClientIds): string | undefined {
  if (platform === 'web') return ids.web;
  if (platform === 'ios') return ids.ios;
  if (platform === 'android') return ids.android;
  return undefined;
}

/** `123-abc.apps.googleusercontent.com` → `com.googleusercontent.apps.123-abc`. */
export function reverseClientId(clientId: string): string {
  return clientId.split('.').reverse().join('.');
}

export function googleSupported(platform: string, ids: GoogleClientIds): boolean {
  if (!clientIdFor(platform, ids)) return false;
  // Expo Go no puede recibir la redirección de Google en iOS/Android.
  return platform === 'web' || Constants.executionEnvironment !== ExecutionEnvironment.StoreClient;
}

export async function getGoogleIdToken(
  nonce: string,
  ids: GoogleClientIds,
  platform: string = Platform.OS,
): Promise<string> {
  const clientId = clientIdFor(platform, ids);
  if (!clientId || !googleSupported(platform, ids)) {
    throw new AuthError({ kind: 'api', status: 404, code: 'provider_disabled' });
  }
  const web = platform === 'web';
  const redirectUri = web
    ? AuthSession.makeRedirectUri({ path: 'auth' })
    : `${reverseClientId(clientId)}:/oauthredirect`;
  const request = new AuthSession.AuthRequest({
    clientId,
    redirectUri,
    scopes: ['openid', 'email', 'profile'],
    responseType: web ? AuthSession.ResponseType.IdToken : AuthSession.ResponseType.Code,
    usePKCE: !web,
    extraParams: { nonce, prompt: 'select_account' },
  });
  let result: AuthSession.AuthSessionResult;
  try {
    result = await request.promptAsync(DISCOVERY);
  } catch {
    throw new AuthError({ kind: 'network' });
  }
  if (result.type === 'cancel' || result.type === 'dismiss' || result.type === 'locked') {
    throw new SocialSignInCancelled();
  }
  if (result.type !== 'success') {
    throw new AuthError({ kind: 'api', status: 401, code: 'invalid_provider_token' });
  }
  if (web) {
    const idToken = result.params.id_token;
    if (!idToken) throw new AuthError({ kind: 'api', status: 401, code: 'invalid_provider_token' });
    return idToken;
  }
  const code = result.params.code;
  if (!code || !request.codeVerifier) {
    throw new AuthError({ kind: 'api', status: 401, code: 'invalid_provider_token' });
  }
  try {
    const tokens = await AuthSession.exchangeCodeAsync(
      { clientId, code, redirectUri, extraParams: { code_verifier: request.codeVerifier } },
      DISCOVERY,
    );
    if (!tokens.idToken) throw new Error('no id_token');
    return tokens.idToken;
  } catch {
    throw new AuthError({ kind: 'api', status: 401, code: 'invalid_provider_token' });
  }
}
