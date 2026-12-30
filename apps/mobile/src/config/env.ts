export type AppEnv = 'development' | 'test' | 'staging' | 'production';

export interface Env {
  apiUrl: string;
  appEnv: AppEnv;
  /** Inicio de sesión con Apple habilitado en este build (iOS; requiere capability y servidor). */
  appleSignIn: boolean;
  /** Client IDs públicos de Google (OAuth) por plataforma; vacíos = Google no disponible. */
  google: { web?: string; ios?: string; android?: string };
}

const APP_ENVS: readonly AppEnv[] = ['development', 'test', 'staging', 'production'];

function pick<T extends string>(
  name: string,
  raw: string | undefined,
  allowed: readonly T[],
  fallback: T,
): T {
  if (raw === undefined || raw === '') return fallback;
  if ((allowed as readonly string[]).includes(raw)) return raw as T;
  throw new Error(`Invalid ${name}="${raw}". Allowed: ${allowed.join(', ')}`);
}

export interface ParseOptions {
  /**
   * Build compilado para publicar (no `expo start` ni Jest): `EXPO_PUBLIC_APP_ENV` es obligatorio,
   * para que un build sin configurar nunca sea en silencio desarrollo + mock + localhost.
   */
  release?: boolean;
}

export function parseEnv(
  source: Record<string, string | undefined>,
  { release = false }: ParseOptions = {},
): Env {
  if (release && !source.EXPO_PUBLIC_APP_ENV) {
    throw new Error(
      'EXPO_PUBLIC_APP_ENV is required in release builds (production, staging, test or development).',
    );
  }
  // Fase 14: el modo demo y los datos simulados se han retirado. Una variable antigua con `mock`
  // se rechaza en vez de ignorarse en silencio (nunca hay datos ficticios en la app).
  if (source.EXPO_PUBLIC_DATA_SOURCE && source.EXPO_PUBLIC_DATA_SOURCE !== 'api') {
    throw new Error(
      'EXPO_PUBLIC_DATA_SOURCE was retired in phase 14: the app always uses the API.',
    );
  }
  const appEnv = pick('EXPO_PUBLIC_APP_ENV', source.EXPO_PUBLIC_APP_ENV, APP_ENVS, 'development');
  const deployed = appEnv === 'production' || (release && appEnv === 'staging');
  if (deployed && !source.EXPO_PUBLIC_API_URL) {
    throw new Error(`EXPO_PUBLIC_API_URL is required (https) when EXPO_PUBLIC_APP_ENV=${appEnv}.`);
  }
  const apiUrl = source.EXPO_PUBLIC_API_URL || 'http://localhost:8000';
  let url: URL;
  try {
    url = new URL(apiUrl);
  } catch {
    throw new Error(`Invalid EXPO_PUBLIC_API_URL="${apiUrl}"`);
  }
  if (deployed && url.protocol !== 'https:') {
    throw new Error(`EXPO_PUBLIC_API_URL must use https when EXPO_PUBLIC_APP_ENV=${appEnv}.`);
  }
  if (appEnv === 'production' && /^https:\/\/(localhost|127\.|0\.0\.0\.0|\[::1\])/i.test(apiUrl)) {
    throw new Error('EXPO_PUBLIC_API_URL cannot point to localhost in production.');
  }
  const clean = (v: string | undefined) => (v && v.trim() ? v.trim() : undefined);
  return {
    apiUrl,
    appEnv,
    appleSignIn: source.EXPO_PUBLIC_APPLE_SIGN_IN === 'true',
    google: {
      web: clean(source.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID),
      ios: clean(source.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID),
      android: clean(source.EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID),
    },
  };
}

let cached: Env | undefined;

/** Expo inlines EXPO_PUBLIC_* only for static `process.env.NAME` access. */
export function getEnv(): Env {
  cached ??= parseEnv(
    {
      EXPO_PUBLIC_DATA_SOURCE: process.env.EXPO_PUBLIC_DATA_SOURCE,
      EXPO_PUBLIC_API_URL: process.env.EXPO_PUBLIC_API_URL,
      EXPO_PUBLIC_APP_ENV: process.env.EXPO_PUBLIC_APP_ENV,
      EXPO_PUBLIC_APPLE_SIGN_IN: process.env.EXPO_PUBLIC_APPLE_SIGN_IN,
      EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID: process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID,
      EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID: process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID,
      EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID: process.env.EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID,
    },
    // `__DEV__` es false en todo bundle de producción (export web, APK/IPA, actualizaciones).
    { release: typeof __DEV__ !== 'undefined' && !__DEV__ },
  );
  return cached;
}
