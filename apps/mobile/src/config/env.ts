export type DataSource = 'mock' | 'api';
export type AppEnv = 'development' | 'test' | 'staging' | 'production';

export interface Env {
  dataSource: DataSource;
  apiUrl: string;
  appEnv: AppEnv;
  /** Inicio de sesión con Apple habilitado en este build (iOS; requiere capability y servidor). */
  appleSignIn: boolean;
}

const DATA_SOURCES: readonly DataSource[] = ['mock', 'api'];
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

export function parseEnv(source: Record<string, string | undefined>): Env {
  const dataSource = pick(
    'EXPO_PUBLIC_DATA_SOURCE',
    source.EXPO_PUBLIC_DATA_SOURCE,
    DATA_SOURCES,
    'mock',
  );
  const appEnv = pick('EXPO_PUBLIC_APP_ENV', source.EXPO_PUBLIC_APP_ENV, APP_ENVS, 'development');
  const apiUrl = source.EXPO_PUBLIC_API_URL || 'http://localhost:8000';
  try {
    new URL(apiUrl);
  } catch {
    throw new Error(`Invalid EXPO_PUBLIC_API_URL="${apiUrl}"`);
  }
  if (appEnv === 'production' && new URL(apiUrl).protocol !== 'https:') {
    throw new Error('EXPO_PUBLIC_API_URL must use https when EXPO_PUBLIC_APP_ENV=production.');
  }
  if (appEnv === 'production' && dataSource === 'mock') {
    throw new Error('Mock data source is not allowed when EXPO_PUBLIC_APP_ENV=production.');
  }
  return { dataSource, apiUrl, appEnv, appleSignIn: source.EXPO_PUBLIC_APPLE_SIGN_IN === 'true' };
}

let cached: Env | undefined;

/** Expo inlines EXPO_PUBLIC_* only for static `process.env.NAME` access. */
export function getEnv(): Env {
  cached ??= parseEnv({
    EXPO_PUBLIC_DATA_SOURCE: process.env.EXPO_PUBLIC_DATA_SOURCE,
    EXPO_PUBLIC_API_URL: process.env.EXPO_PUBLIC_API_URL,
    EXPO_PUBLIC_APP_ENV: process.env.EXPO_PUBLIC_APP_ENV,
    EXPO_PUBLIC_APPLE_SIGN_IN: process.env.EXPO_PUBLIC_APPLE_SIGN_IN,
  });
  return cached;
}
