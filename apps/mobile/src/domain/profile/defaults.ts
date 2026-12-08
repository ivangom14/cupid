import { birthDateParts } from './age';
import { PROFILE_LIMITS as LIMITS } from './catalog';
import type { MyProfile, ProfileFormValues, SearchPreferences } from './types';

const DEFAULT_DISTANCE_KM = 50;
const AGE_MARGIN = 8;

/** Preferencias iniciales: sin géneros (hay que elegirlos), franja ±8 años y 50 km. */
export function defaultPreferences(declaredAge: number | null): SearchPreferences {
  const base = declaredAge ?? 30;
  return {
    genders: [],
    ageMin: Math.max(LIMITS.minAge, base - AGE_MARGIN),
    ageMax: Math.min(LIMITS.maxAge, base + AGE_MARGIN),
    maxDistanceKm: DEFAULT_DISTANCE_KM,
    intents: [],
    strict: { age: true, distance: false, intent: false },
  };
}

export function emptyFormValues(): ProfileFormValues {
  return {
    firstName: '',
    birthDate: { day: '', month: '', year: '' },
    city: '',
    gender: null,
    photos: [],
    bio: '',
    occupation: '',
    interests: [],
    lifestyle: [],
    traits: [],
    intent: null,
    prompts: [],
    preferences: null,
  };
}

/** Perfil guardado → valores editables del formulario. */
export function profileToFormValues(profile: MyProfile): ProfileFormValues {
  return {
    firstName: profile.basics.firstName,
    birthDate: birthDateParts(profile.basics.birthDate),
    city: profile.basics.city ?? '',
    gender: profile.basics.gender,
    photos: profile.photos.map((p) => ({ ...p })),
    bio: profile.about.bio,
    occupation: profile.about.occupation ?? '',
    interests: [...profile.about.interests],
    lifestyle: [...profile.about.lifestyle],
    traits: [...profile.about.traits],
    intent: profile.intent,
    prompts: profile.prompts.map((p) => ({ ...p })),
    preferences: profile.preferences
      ? { ...profile.preferences, genders: [...profile.preferences.genders] }
      : null,
  };
}
