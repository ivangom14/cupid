// Mapeos entre los tipos de la API (generados) y los de dominio de la app.
import type {
  MyProfile as ApiMyProfile,
  OnboardingDraft,
  PhotoMeta,
} from '@/contracts/api.generated';
import {
  GENDER_IDS,
  INTEREST_IDS,
  LIFESTYLE_IDS,
  MIME_TYPES,
  PROMPT_IDS,
  TRAIT_IDS,
  emptyFormValues,
  type Gender,
  type InterestId,
  type LifestyleId,
  type MyPhoto,
  type MyProfile,
  type MyPrompt,
  type PhotoMimeType,
  type ProfileDraft,
  type ProfileFormValues,
  type PromptId,
  type SearchPreferences,
  type TraitId,
  type WizardStepId,
} from '@/domain/profile';

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v);
const isStr = (v: unknown): v is string => typeof v === 'string';
const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const strList = (v: unknown, known: ReadonlySet<string>): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => isStr(x) && known.has(x)) : [];

const STEPS: readonly WizardStepId[] = [
  'basics',
  'photos',
  'about',
  'preferences',
  'prompts',
  'preview',
];

/** Foto del servidor → foto de dominio (URLs firmadas absolutas; nunca se persisten). */
export function toMyPhoto(meta: PhotoMeta, absoluteUrl: (path: string) => string): MyPhoto {
  const url = absoluteUrl(meta.urls.full);
  return {
    id: meta.id,
    ref: {
      kind: 'remote',
      url,
      thumbUrl: absoluteUrl(meta.urls.thumb),
      urlsExpireAt: meta.urlsExpireAt,
    },
    source: { uri: url },
    width: meta.width,
    height: meta.height,
    mimeType: (MIME_TYPES.has(meta.mimeType) ? meta.mimeType : 'image/webp') as PhotoMimeType,
    byteSize: meta.byteSize,
    processingStatus: meta.processingStatus,
    moderationStatus: meta.moderationStatus,
    ...(meta.crop ? { crop: { ...meta.crop } } : {}),
  };
}

export function toMyProfile(api: ApiMyProfile, photos: MyPhoto[]): MyProfile {
  const { preferences } = api;
  let prefs: SearchPreferences | null = null;
  if (preferences) {
    const { version: _version, ...rest } = preferences;
    void _version;
    prefs = { ...rest, genders: [...rest.genders] };
  }
  return {
    basics: {
      firstName: api.basics.firstName ?? '',
      birthDate: api.basics.birthDate ?? '',
      city: api.basics.city?.name ?? null,
      cityId: api.basics.city?.id ?? null,
      gender: api.basics.gender,
    },
    about: {
      bio: api.about.bio,
      occupation: api.about.occupation,
      interests: [...api.about.interests],
      lifestyle: [...api.about.lifestyle],
      traits: [...api.about.traits],
    },
    prompts: api.prompts.map((p) => ({ questionId: p.questionId, answer: p.answer })),
    photos,
    preferences: prefs,
    updatedAt: api.updatedAt ?? '',
    version: api.version,
    ...(preferences ? { preferencesVersion: preferences.version } : {}),
    status: api.profileStatus,
    eligibility: api.eligibility,
    completeness: api.completeness,
  };
}

function parsePrompts(raw: unknown): MyPrompt[] {
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((p) =>
    isObj(p) && isStr(p.questionId) && PROMPT_IDS.has(p.questionId) && isStr(p.answer)
      ? [{ questionId: p.questionId as PromptId, answer: p.answer }]
      : [],
  );
}

function parsePreferences(raw: unknown): SearchPreferences | null {
  if (!isObj(raw) || !isNum(raw.ageMin) || !isNum(raw.ageMax) || !isNum(raw.maxDistanceKm)) {
    return null;
  }
  return {
    genders: strList(raw.genders, GENDER_IDS) as Gender[],
    anyGender: raw.anyGender === true,
    ageMin: raw.ageMin,
    ageMax: raw.ageMax,
    maxDistanceKm: raw.maxDistanceKm,
  };
}

/** Valores del asistente guardados en el servidor → formulario (sin fotos: son las del servidor). */
export function draftValuesToForm(values: Obj, photos: MyPhoto[]): ProfileFormValues {
  const base = emptyFormValues();
  return {
    ...base,
    firstName: isStr(values.firstName) ? values.firstName : base.firstName,
    city: isStr(values.city) ? values.city : base.city,
    cityId: isStr(values.cityId) ? values.cityId : null,
    gender:
      isStr(values.gender) && GENDER_IDS.has(values.gender) ? (values.gender as Gender) : null,
    photos,
    bio: isStr(values.bio) ? values.bio : base.bio,
    occupation: isStr(values.occupation) ? values.occupation : base.occupation,
    interests: strList(values.interests, INTEREST_IDS) as InterestId[],
    lifestyle: strList(values.lifestyle, LIFESTYLE_IDS) as LifestyleId[],
    traits: strList(values.traits, TRAIT_IDS) as TraitId[],
    prompts: parsePrompts(values.prompts),
    preferences: parsePreferences(values.preferences),
  };
}

export function toDraft(draft: OnboardingDraft, photos: MyPhoto[]): ProfileDraft {
  const step = STEPS.includes(draft.step as WizardStepId) ? (draft.step as WizardStepId) : 'basics';
  return { step, values: draftValuesToForm(draft.values, photos), updatedAt: draft.updatedAt };
}

/**
 * Formulario → valores que se envían al servidor. Sin fotos (viven en el servidor) y sin fecha de
 * nacimiento (es de la cuenta); texto tal como se escribe.
 */
export function formToDraftValues(values: ProfileFormValues): Record<string, unknown> {
  return {
    firstName: values.firstName,
    city: values.city,
    cityId: values.cityId,
    gender: values.gender,
    bio: values.bio,
    occupation: values.occupation,
    interests: values.interests,
    lifestyle: values.lifestyle,
    traits: values.traits,
    prompts: values.prompts,
    preferences: values.preferences,
  };
}
