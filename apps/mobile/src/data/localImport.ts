// Datos locales anteriores a la Fase 4 (perfil y borrador guardados en este dispositivo, en el
// ámbito de la cuenta). Solo se LEEN para ofrecer su importación; nada se envía hasta que la
// persona guarda, y solo se borran tras guardar con éxito o al «Empezar de cero». Nunca en demo.
import AsyncStorage from '@react-native-async-storage/async-storage';

import type { StorageScope } from '@/domain/auth/types';
import { profileToFormValues, type ProfileFormValues, type WizardStepId } from '@/domain/profile';

import {
  LEGACY_MY_PROFILE_STORAGE_KEY,
  LEGACY_PROFILE_DRAFT_STORAGE_KEY,
  MY_PROFILE_STORAGE_KEY,
  PROFILE_DRAFT_STORAGE_KEY,
  createMockMyProfileRepository,
} from './mock';
import { scopedKey } from './storageScope';

export interface LocalProfileData {
  /** Valores precargables en el asistente (sin fotos: no se importan). */
  values: ProfileFormValues;
  step: WizardStepId;
  /** Tenía fotos en este dispositivo (se avisa de que hay que volver a añadirlas). */
  hadPhotos: boolean;
}

const KEYS = [
  MY_PROFILE_STORAGE_KEY,
  PROFILE_DRAFT_STORAGE_KEY,
  LEGACY_MY_PROFILE_STORAGE_KEY,
  LEGACY_PROFILE_DRAFT_STORAGE_KEY,
];

/** Lee el perfil/borrador local del ámbito de una cuenta; `null` si no hay nada válido. */
export async function readLocalProfileData(scope: StorageScope): Promise<LocalProfileData | null> {
  if (scope.kind !== 'account') return null;
  const local = createMockMyProfileRepository({
    scope,
    delay: () => Promise.resolve(),
    persist: true,
  });
  const [draft, profile] = await Promise.all([local.getDraft(), local.getMyProfile()]);
  const source = draft
    ? { values: draft.values, step: draft.step }
    : profile
      ? { values: profileToFormValues(profile), step: 'basics' as const }
      : null;
  if (!source) return null;
  return {
    values: { ...source.values, photos: [] },
    step: source.step,
    hadPhotos: source.values.photos.length > 0,
  };
}

/** Borra el perfil y el borrador locales (anteriores a la Fase 4) de la cuenta. */
export async function clearLocalProfileData(scope: StorageScope): Promise<void> {
  if (scope.kind !== 'account') return;
  try {
    await AsyncStorage.multiRemove(KEYS.map((k) => scopedKey(scope, k)));
  } catch {
    // best-effort
  }
}
