import {
  PROFILE_LIMITS as L,
  defaultPreferences,
  declaredAge,
  parseBirthDate,
  toPublicProfile,
  validateAbout,
  validateBasics,
  validateIntent,
  validatePreferences,
  validatePrompts,
  type FieldError,
  type MyProfile,
  type MyProfileInput,
  type ProfileFormValues,
  type SearchPreferences,
  type WizardStepId,
} from '@/domain/profile';
import type { PublicProfile } from '@/domain';

import { errorMessage } from './messages';

/** Orden de los pasos del asistente. Solo Cupido ⇒ únicamente «basics». */
export const ALL_STEPS: readonly WizardStepId[] = [
  'basics',
  'photos',
  'about',
  'intent',
  'preferences',
  'prompts',
  'preview',
];

export const stepsFor = (seeking: boolean): readonly WizardStepId[] =>
  seeking ? ALL_STEPS : ['basics'];

export const STEP_TITLES: Record<WizardStepId, string> = {
  basics: 'Lo básico',
  photos: 'Tus fotos',
  about: 'Sobre ti',
  intent: 'Qué buscas',
  preferences: 'Tus preferencias',
  prompts: 'Tus preguntas',
  preview: 'Vista previa',
};

export interface ValidationContext {
  /** Rol «Busco pareja» activo: exige ciudad, género, foto, intención y preferencias. */
  seeking: boolean;
  today: Date;
}

const err = (field: string, code: FieldError['code']): FieldError => ({ field, code });

/** Fecha ISO del formulario: '' si está vacía, o una cadena no válida si está mal escrita. */
export function birthDateValue(values: ProfileFormValues): string {
  const { day, month, year } = values.birthDate;
  if (!day.trim() && !month.trim() && !year.trim()) return '';
  return parseBirthDate(values.birthDate) ?? 'invalid';
}

export function ageOf(values: ProfileFormValues, today: Date): number | null {
  const iso = parseBirthDate(values.birthDate);
  return iso ? declaredAge(iso, today) : null;
}

/** Preferencias presentes (prellenadas con las de por defecto si faltan). */
export function ensurePreferences(values: ProfileFormValues, today: Date): ProfileFormValues {
  if (values.preferences) return values;
  return { ...values, preferences: defaultPreferences(ageOf(values, today)) };
}

export function validateStep(
  step: WizardStepId,
  values: ProfileFormValues,
  ctx: ValidationContext,
): FieldError[] {
  switch (step) {
    case 'basics': {
      const errors = validateBasics(
        {
          firstName: values.firstName,
          birthDate: birthDateValue(values),
          city: values.city,
          gender: values.gender,
        },
        ctx.today,
      );
      if (ctx.seeking) {
        if (!values.city.trim() && !errors.some((e) => e.field === 'basics.city')) {
          errors.push(err('basics.city', 'required'));
        }
        if (!values.gender) errors.push(err('basics.gender', 'required'));
      }
      return errors;
    }
    case 'photos': {
      const errors: FieldError[] = [];
      if (values.photos.length > L.photosMax) errors.push(err('photos', 'too_many'));
      if (ctx.seeking && values.photos.length < L.photosMinForSeeking) {
        errors.push(err('photos', 'required'));
      }
      return errors;
    }
    case 'about':
      return validateAbout({
        bio: values.bio,
        occupation: values.occupation,
        interests: values.interests,
        lifestyle: values.lifestyle,
        traits: values.traits,
      });
    case 'intent': {
      const errors = validateIntent(values.intent);
      if (ctx.seeking && !values.intent) errors.push(err('intent', 'required'));
      return errors;
    }
    case 'preferences': {
      const prefs = ensurePreferences(values, ctx.today).preferences as SearchPreferences;
      const errors = validatePreferences(prefs);
      if (prefs.genders.length === 0) errors.push(err('preferences.genders', 'required'));
      return errors;
    }
    case 'prompts':
      return validatePrompts(values.prompts);
    case 'preview':
      return [];
  }
}

/** Paso al que pertenece un campo de error (para saltar al primero con errores). */
export function stepOfField(field: string): WizardStepId {
  if (field.startsWith('basics.')) return 'basics';
  if (field.startsWith('photo')) return 'photos';
  if (field.startsWith('about.')) return 'about';
  if (field.startsWith('intent')) return 'intent';
  if (field.startsWith('preferences.')) return 'preferences';
  if (field.startsWith('prompts')) return 'prompts';
  return 'basics';
}

/** Primer mensaje de error de un campo (o de sus elementos `campo[i]`), o null. */
export function fieldMessage(errors: readonly FieldError[], field: string): string | null {
  const found = errors.find((e) => e.field === field || e.field.startsWith(`${field}[`));
  return found ? errorMessage(found.code, found.field) : null;
}

export function toProfileInput(values: ProfileFormValues): MyProfileInput {
  return {
    basics: {
      firstName: values.firstName.trim(),
      birthDate: parseBirthDate(values.birthDate) ?? '',
      city: values.city.trim() || null,
      gender: values.gender,
    },
    about: {
      bio: values.bio.trim(),
      occupation: values.occupation.trim() || null,
      interests: values.interests,
      lifestyle: values.lifestyle,
      traits: values.traits,
    },
    intent: values.intent,
    prompts: values.prompts.map((p) => ({ questionId: p.questionId, answer: p.answer.trim() })),
    photos: values.photos,
  };
}

/** Perfil provisional para la vista previa; null si faltan datos mínimos. */
export function valuesToPublicProfile(
  values: ProfileFormValues,
  today: Date,
): PublicProfile | null {
  const input = toProfileInput(values);
  if (!input.basics.firstName || !input.basics.birthDate) return null;
  const profile: MyProfile = { ...input, preferences: null, updatedAt: today.toISOString() };
  return toPublicProfile(profile, today);
}

/** Etiqueta discreta: el perfil de la demo vive solo en el dispositivo (nunca «cuenta»). */
export const DEMO_PROFILE_NOTE = 'Perfil de prueba · solo en este dispositivo';

export const SAVE_ERROR_MESSAGE = 'No hemos podido guardar tu perfil. Inténtalo de nuevo.';
