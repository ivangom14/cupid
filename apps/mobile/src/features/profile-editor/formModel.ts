import {
  PROFILE_LIMITS as L,
  defaultPreferences,
  declaredAge,
  parseBirthDate,
  toPublicProfile,
  validateAbout,
  validateBasics,
  validateBirthDateParts,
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

import { birthDateMessage, errorMessage } from './messages';

/** Orden de los pasos del asistente. Solo Cupido ⇒ únicamente «basics». */
export const ALL_STEPS: readonly WizardStepId[] = [
  'basics',
  'photos',
  'about',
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
  preferences: 'Tus preferencias',
  prompts: 'Tus preguntas',
  preview: 'Vista previa',
};

export interface ValidationContext {
  /** Rol «Busco pareja» activo: exige ciudad, género, foto y preferencias. */
  seeking: boolean;
  today: Date;
  /**
   * Cuentas (Fase 4): la ciudad se elige del catálogo del servidor (se guarda `cityId`); un texto
   * sin municipio elegido no vale. En la demo se admite también texto libre (datos anteriores).
   */
  requireCityId?: boolean;
}

const err = (field: string, code: FieldError['code']): FieldError => ({ field, code });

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
          birthDate: parseBirthDate(values.birthDate) ?? '',
          city: values.city,
          gender: values.gender,
        },
        ctx.today,
      ).filter((e) => e.field !== 'basics.birthDate');
      // La fecha se valida desde los tres selectores (incompleta, 31 de febrero, menor de 18…).
      const birthError = validateBirthDateParts(values.birthDate, ctx.today);
      if (birthError) errors.push(err('basics.birthDate', birthError));
      if (ctx.requireCityId && values.city.trim() && !values.cityId) {
        if (!errors.some((e) => e.field === 'basics.city')) {
          errors.push(err('basics.city', 'unknown_option'));
        }
      }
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
    case 'preferences': {
      const prefs = ensurePreferences(values, ctx.today).preferences as SearchPreferences;
      const errors = validatePreferences(prefs);
      // Sin géneros y sin «Cualquier género» no hay elección: nunca se interpreta como «cualquiera».
      if (prefs.genders.length === 0 && !prefs.anyGender) {
        errors.push(err('preferences.genders', 'required'));
      }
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
      cityId: values.cityId,
      gender: values.gender,
    },
    about: {
      bio: values.bio.trim(),
      occupation: values.occupation.trim() || null,
      interests: values.interests,
      lifestyle: values.lifestyle,
      traits: values.traits,
    },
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
/** Aviso de conflicto de versión (409): otro dispositivo guardó antes. */
export const VERSION_CONFLICT_MESSAGE =
  'Este perfil se ha actualizado desde otro dispositivo. Hemos cargado la versión más reciente; revisa tus cambios y vuelve a guardar.';

export const CONNECTION_ERROR_MESSAGE =
  'No hemos podido conectar con el servidor. Comprueba tu conexión e inténtalo de nuevo.';

export const DEMO_PROFILE_NOTE = 'Perfil de prueba · solo en este dispositivo';

export const SAVE_ERROR_MESSAGE = 'No hemos podido guardar tu perfil. Inténtalo de nuevo.';

/** «Guardar y seguir luego» sin «Lo básico» completo: no se sale con un perfil vacío. */
export const SAVE_LATER_BLOCKED_MESSAGE =
  'Para seguir luego, completa antes «Lo básico»: así tu perfil no queda vacío.';

/** Campo del formulario al que pertenece un error (para saber si la persona lo ha tocado). */
export function formKeyOfField(field: string): keyof ProfileFormValues {
  if (field.startsWith('basics.')) {
    const name = field.slice('basics.'.length);
    if (name === 'firstName' || name === 'birthDate' || name === 'city' || name === 'gender') {
      return name;
    }
    return 'firstName';
  }
  if (field.startsWith('photo')) return 'photos';
  if (field.startsWith('about.')) {
    const name = field.slice('about.'.length).replace(/\[.*$/, '');
    if (
      name === 'occupation' ||
      name === 'interests' ||
      name === 'lifestyle' ||
      name === 'traits'
    ) {
      return name;
    }
    return 'bio';
  }
  if (field.startsWith('prompts')) return 'prompts';
  return 'preferences';
}

/**
 * Errores que se muestran bajo cada campo: los de campos tocados o todos si se intentó avanzar.
 * La fecha incompleta solo se muestra al intentar avanzar (mientras se eligen día, mes y año no
 * se avisa de que «falta»); una fecha completa pero imposible, futura o de menor se avisa al momento.
 */
export function visibleErrors(
  errors: readonly FieldError[],
  touched: ReadonlySet<keyof ProfileFormValues>,
  attempted: boolean,
): FieldError[] {
  if (attempted) return [...errors];
  return errors.filter((e) => {
    // Fecha completa pero imposible/futura/menor: se avisa siempre (también al recuperar un borrador).
    if (e.field === 'basics.birthDate') return e.code !== 'required';
    return touched.has(formKeyOfField(e.field));
  });
}

const lowerFirst = (text: string) => text.charAt(0).toLowerCase() + text.slice(1);
const HELP_MAX = 2;

/** Línea de ayuda bajo «Siguiente» cuando está desactivado: qué falta, en pocas palabras. */
export function nextHelpText(errors: readonly FieldError[], values: ProfileFormValues): string {
  const messages: string[] = [];
  for (const e of errors) {
    const message =
      e.field === 'basics.birthDate'
        ? birthDateMessage(e.code, values.birthDate)
        : errorMessage(e.code, e.field);
    const text = lowerFirst(message);
    if (!messages.includes(text)) messages.push(text);
  }
  const shown = messages.slice(0, HELP_MAX).join('; ');
  return `Para continuar: ${shown}${messages.length > HELP_MAX ? '…' : '.'}`;
}
