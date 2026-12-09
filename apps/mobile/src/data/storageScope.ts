// Aislamiento del almacenamiento local por ámbito (cuenta o demo). Fase 3.
// Todas las claves de datos de usuario/demo pasan a `cupii.scope.<accountId|demo>.<clave>`.
import AsyncStorage from '@react-native-async-storage/async-storage';

import type { StorageScope } from '@/domain/auth/types';

export const DEMO_SCOPE: StorageScope = { kind: 'demo' };

const PREFIX = 'cupii.scope.';

export function scopeId(scope: StorageScope): string {
  return scope.kind === 'demo' ? 'demo' : scope.accountId;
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
];

export async function purgeLegacyUnscopedKeys(): Promise<void> {
  try {
    await AsyncStorage.multiRemove([...LEGACY_UNSCOPED_KEYS]);
  } catch {
    // best-effort
  }
}

/** Borra todos los datos locales de un ámbito (eliminación de cuenta, reinicio de demo). */
export async function clearScope(scope: StorageScope): Promise<void> {
  try {
    const prefix = scopePrefix(scope);
    const keys = (await AsyncStorage.getAllKeys()).filter((k) => k.startsWith(prefix));
    if (keys.length > 0) await AsyncStorage.multiRemove(keys);
  } catch {
    // best-effort
  }
}

/** Clave completa del ámbito demo (útil en pruebas y en el reinicio de la demo). */
export const demoKey = (key: string): string => scopedKey(DEMO_SCOPE, key);
