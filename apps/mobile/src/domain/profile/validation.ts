import { declaredAge, isAfter, parseIsoDate, toIsoDate, type DateInput } from './age';
import {
  GENDER_IDS,
  INTEREST_IDS,
  LIFESTYLE_IDS,
  MIME_TYPES,
  PROFILE_LIMITS as LIMITS,
  PROMPT_IDS,
  TRAIT_IDS,
  lifestyleCategoryOf,
} from './catalog';
import { validateCrop } from './crop';
import type {
  FieldError,
  MyProfileInput,
  RawAbout,
  RawBasics,
  RawPhoto,
  RawPreferences,
  RawPrompt,
  ValidationCode,
} from './types';

// Reglas idénticas a `apps/api/.../profiles/domain/rules.py`; las comprueban los mismos casos
// (`contracts/validation-cases.json`). Cualquier cambio de regla se hace en AMBOS lados.

/** Error de validación del dominio, con rutas camelCase (`basics.firstName`, `prompts[1].answer`). */
export class ProfileValidationError extends Error {
  readonly errors: FieldError[];

  constructor(errors: FieldError[]) {
    super('Profile validation failed.');
    this.name = 'ProfileValidationError';
    this.errors = errors;
    Object.setPrototypeOf(this, ProfileValidationError.prototype);
  }
}

const err = (field: string, code: ValidationCode): FieldError => ({ field, code });
const length = (s: string) => [...s].length; // puntos de código, como Python `len`
const NAME_FORMAT = /^\p{L}[\p{L} \-'’]*$/u;

function checkIds(
  values: readonly string[],
  known: ReadonlySet<string>,
  path: string,
  max: number,
  errors: FieldError[],
): (string | null)[] {
  if (values.length > max) errors.push(err(path, 'too_many'));
  const seen = new Set<string>();
  return values.map((value, index) => {
    if (!known.has(value)) {
      errors.push(err(`${path}[${index}]`, 'unknown_option'));
      return null;
    }
    if (seen.has(value)) {
      errors.push(err(`${path}[${index}]`, 'duplicate'));
      return null;
    }
    seen.add(value);
    return value;
  });
}

/** `firstName` y `birthDate` son obligatorios cuando la sección está presente. */
export function validateBasics(raw: RawBasics, today: DateInput): FieldError[] {
  const errors: FieldError[] = [];
  const name = (raw.firstName ?? '').trim();
  if (!name) errors.push(err('basics.firstName', 'required'));
  else if (length(name) > LIMITS.firstNameMax) errors.push(err('basics.firstName', 'too_long'));
  else if (!NAME_FORMAT.test(name)) errors.push(err('basics.firstName', 'invalid_format'));

  // Cuentas (Fase 4): la fecha es de la cuenta y no forma parte del perfil; solo se valida si llega.
  if (raw.birthDate !== undefined) {
    const birthRaw = (raw.birthDate ?? '').trim();
    if (!birthRaw) errors.push(err('basics.birthDate', 'required'));
    else if (!parseIsoDate(birthRaw)) errors.push(err('basics.birthDate', 'invalid_date'));
    else if (isAfter(birthRaw, toIsoDate(today)))
      errors.push(err('basics.birthDate', 'future_date'));
    else {
      const age = declaredAge(birthRaw, today);
      if (age < LIMITS.minAge) errors.push(err('basics.birthDate', 'underage'));
      else if (age > LIMITS.maxAge) errors.push(err('basics.birthDate', 'too_old'));
    }
  }

  // El municipio se elige del catálogo: un código INE de 5 dígitos (la existencia la comprueba el servidor).
  const cityId = (raw.cityId ?? '').trim();
  if (cityId && !/^[0-9]{5}$/.test(cityId)) errors.push(err('basics.cityId', 'unknown_option'));

  const city = (raw.city ?? '').trim();
  if (city) {
    if (length(city) < LIMITS.cityMin) errors.push(err('basics.city', 'too_short'));
    else if (length(city) > LIMITS.cityMax) errors.push(err('basics.city', 'too_long'));
  }

  const gender = (raw.gender ?? '').trim();
  if (gender && !GENDER_IDS.has(gender)) errors.push(err('basics.gender', 'unknown_option'));
  return errors;
}

export function validateAbout(raw: RawAbout): FieldError[] {
  const errors: FieldError[] = [];
  if (length((raw.bio ?? '').trim()) > LIMITS.bioMax) errors.push(err('about.bio', 'too_long'));
  if (length((raw.occupation ?? '').trim()) > LIMITS.occupationMax) {
    errors.push(err('about.occupation', 'too_long'));
  }
  checkIds(raw.interests ?? [], INTEREST_IDS, 'about.interests', LIMITS.interestsMax, errors);
  const lifestyle = checkIds(
    raw.lifestyle ?? [],
    LIFESTYLE_IDS,
    'about.lifestyle',
    LIMITS.lifestyleMax,
    errors,
  );
  const exclusiveTaken = new Set<string>();
  lifestyle.forEach((option, index) => {
    if (option === null) return;
    const category = lifestyleCategoryOf(option);
    if (!category?.exclusive) return;
    if (exclusiveTaken.has(category.id)) {
      errors.push(err(`about.lifestyle[${index}]`, 'exclusive_conflict'));
    }
    exclusiveTaken.add(category.id);
  });
  checkIds(raw.traits ?? [], TRAIT_IDS, 'about.traits', LIMITS.traitsMax, errors);
  return errors;
}

export function validatePrompts(raw: readonly RawPrompt[]): FieldError[] {
  const errors: FieldError[] = [];
  if (raw.length > LIMITS.promptsMax) errors.push(err('prompts', 'too_many'));
  const seen = new Set<string>();
  raw.forEach((item, index) => {
    if (!PROMPT_IDS.has(item.questionId)) {
      errors.push(err(`prompts[${index}].questionId`, 'unknown_option'));
    } else if (seen.has(item.questionId)) {
      errors.push(err(`prompts[${index}].questionId`, 'duplicate'));
    } else seen.add(item.questionId);
    const answer = item.answer.trim();
    if (!answer) errors.push(err(`prompts[${index}].answer`, 'required'));
    else if (length(answer) > LIMITS.promptAnswerMax) {
      errors.push(err(`prompts[${index}].answer`, 'too_long'));
    }
  });
  return errors;
}

export function validatePreferences(raw: RawPreferences): FieldError[] {
  const errors: FieldError[] = [];
  checkIds(raw.genders, GENDER_IDS, 'preferences.genders', GENDER_IDS.size, errors);
  if (raw.anyGender && raw.genders.length > 0) errors.push(err('preferences.genders', 'conflict'));
  const inRange = (n: number) => n >= LIMITS.minAge && n <= LIMITS.maxAge;
  if (!inRange(raw.ageMin)) errors.push(err('preferences.ageMin', 'out_of_range'));
  if (!inRange(raw.ageMax)) errors.push(err('preferences.ageMax', 'out_of_range'));
  if (inRange(raw.ageMin) && inRange(raw.ageMax) && raw.ageMin > raw.ageMax) {
    errors.push(err('preferences.ageMin', 'invalid_range'));
  }
  if (raw.maxDistanceKm < LIMITS.distanceMinKm || raw.maxDistanceKm > LIMITS.distanceMaxKm) {
    errors.push(err('preferences.maxDistanceKm', 'out_of_range'));
  }
  return errors;
}

/** `prefix` = `photo` (registro suelto) o `photos[i]` (dentro del perfil). */
export function validatePhoto(raw: RawPhoto, prefix = 'photo'): FieldError[] {
  const errors: FieldError[] = [];
  if (!MIME_TYPES.has(raw.mimeType)) errors.push(err(`${prefix}.mimeType`, 'unsupported_type'));
  if (raw.byteSize < 1) errors.push(err(`${prefix}.byteSize`, 'out_of_range'));
  else if (raw.byteSize > LIMITS.photoMaxBytes)
    errors.push(err(`${prefix}.byteSize`, 'file_too_large'));
  if (raw.width < LIMITS.photoMinDimension) errors.push(err(`${prefix}.width`, 'too_small'));
  if (raw.height < LIMITS.photoMinDimension) errors.push(err(`${prefix}.height`, 'too_small'));
  if (raw.crop && raw.width > 0 && raw.height > 0) {
    errors.push(...validateCrop(raw.crop, raw.width, raw.height, prefix));
  }
  return errors;
}

/** Valida un perfil completo (lo que hace el repositorio antes de guardar). */
export function validateProfileInput(input: MyProfileInput, today: DateInput): FieldError[] {
  const errors = [
    ...validateBasics(input.basics, today),
    ...validateAbout(input.about),
    ...validatePrompts(input.prompts),
  ];
  if (input.photos.length > LIMITS.photosMax) errors.push(err('photos', 'too_many'));
  input.photos.forEach((photo, index) => {
    // Las fotos de prueba no tienen tamaño en bytes (`byteSize: null`): solo se comprueba el resto.
    const raw = { ...photo, byteSize: photo.byteSize ?? 1 };
    errors.push(...validatePhoto(raw, `photos[${index}]`));
  });
  return errors;
}
