// Aislamiento del almacenamiento local por ámbito de cuenta. Fase 3 (Fase 14: sin demo).
// Todas las claves de datos de usuario pasan a `cupii.scope.<accountId>.<clave>`.
import AsyncStorage from '@react-native-async-storage/async-storage';

import type { StorageScope } from '@/domain/auth/types';

const PREFIX = 'cupii.scope.';

export function scopeId(scope: StorageScope): string {
  return scope.accountId;
}

export function scopePrefix(scope: StorageScope): string {
  return `${PREFIX}${scopeId(scope)}.`;
}

export function scopedKey(scope: StorageScope, key: string): string {
  return `${scopePrefix(scope)}${key}`;
}

/** Claves de la Fase 2 sin ámbito: se borran una vez al arrancar (la demo anterior se pierde). */
export const LEGACY_UNSCOPED_KEYS: readonly string[] = [
  'cupii.roles.v1',
  'cupii.activity.v1',
  'cupii.onboarding.v1',
  'cupii.demo.my-profile.v1',
  'cupii.demo.my-profile.v2',
  'cupii.demo.profile-draft.v1',
  'cupii.demo.profile-draft.v2',
  'cupii.demo.recommendations.v1',
  // Fase 14: el modo demo se ha retirado; su indicador se borra al arrancar.
  'cupii.auth.demo.v1',
];

/** Prefijo de los datos locales del antiguo modo demo (Fase 3–13), borrados al arrancar. */
export const LEGACY_DEMO_PREFIX = `${PREFIX}demo.`;

export async function purgeLegacyUnscopedKeys(): Promise<void> {
  try {
    const demo = (await AsyncStorage.getAllKeys()).filter((k) => k.startsWith(LEGACY_DEMO_PREFIX));
    await AsyncStorage.multiRemove([...LEGACY_UNSCOPED_KEYS, ...demo]);
  } catch {
    // best-effort
  }
}

/** Borra todos los datos locales de un ámbito (eliminación de cuenta). */
export async function clearScope(scope: StorageScope): Promise<void> {
  try {
    const prefix = scopePrefix(scope);
    const keys = (await AsyncStorage.getAllKeys()).filter((k) => k.startsWith(prefix));
    if (keys.length > 0) await AsyncStorage.multiRemove(keys);
  } catch {
    // best-effort
  }
}
