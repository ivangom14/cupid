import AsyncStorage from '@react-native-async-storage/async-storage';

import {
  GENDER_IDS,
  INTENT_IDS,
  INTEREST_IDS,
  LIFESTYLE_IDS,
  MIME_TYPES,
  PROMPT_IDS,
  TRAIT_IDS,
  ProfileValidationError,
  cloneCatalog,
  emptyFormValues,
  validatePreferences,
  validateProfileInput,
  type Gender,
  type InterestId,
  type LifestyleId,
  type MyPhoto,
  type MyPhotoRef,
  type MyProfile,
  type MyProfileInput,
  type MyPrompt,
  type PhotoMimeType,
  type PhotoModerationStatus,
  type PhotoProcessingStatus,
  type ProfileDraft,
  type ProfileFormValues,
  type PromptId,
  type RelationshipIntent,
  type SearchPreferences,
  type TraitId,
  type WizardStepId,
} from '@/domain';

import type { MyProfileRepository } from '../repositories';
import { DEMO_PHOTOS } from './photos.generated';

export const MY_PROFILE_STORAGE_KEY = 'cupii.demo.my-profile.v1';
export const PROFILE_DRAFT_STORAGE_KEY = 'cupii.demo.profile-draft.v1';

const STORAGE_VERSION = 1;
const SAMPLE_PHOTO_COUNT = 8;
const FALLBACK_SIZE = { width: 960, height: 1280 };
const WIZARD_STEPS: readonly WizardStepId[] = [
  'basics',
  'photos',
  'about',
  'intent',
  'preferences',
  'prompts',
  'preview',
];
const PROCESSING: readonly string[] = ['pending_upload', 'processing', 'ready', 'failed'];
const MODERATION: readonly string[] = ['not_reviewed', 'approved', 'rejected'];

export interface MockMyProfileOptions {
  /** Latencia simulada (la misma que el resto de repositorios mock). */
  delay: () => Promise<void>;
  /** Persistir en AsyncStorage (por defecto true). */
  persist: boolean;
  /** Reloj inyectable para pruebas. */
  now?: () => Date;
}

export interface MockMyProfileRepository extends MyProfileRepository {
  /** Borra perfil y borrador (también del almacenamiento). */
  reset(): Promise<void>;
}

// ------------------------------------------------------------------------------ guards
type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v);
const isStr = (v: unknown): v is string => typeof v === 'string';
const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const strList = (v: unknown, known: ReadonlySet<string>): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => isStr(x) && known.has(x)) : [];

// ------------------------------------------------------------------------------ photos
/** Clave de muestra `'<identityId>/<n>'` → módulo de imagen de `DEMO_PHOTOS`. */
function samplePhoto(key: string) {
  const [identity, n] = key.split('/');
  const index = Number(n) - 1;
  return identity && Number.isInteger(index) ? DEMO_PHOTOS[identity]?.[index] : undefined;
}

function isRef(v: unknown): v is MyPhotoRef {
  if (!isObj(v)) return false;
  if (v.kind === 'sample') return isStr(v.key);
  if (v.kind === 'device') return isStr(v.uri);
  if (v.kind === 'remote') return isStr(v.url);
  return false;
}

function resolveSource(ref: MyPhotoRef): MyPhoto['source'] | null {
  switch (ref.kind) {
    case 'sample':
      return samplePhoto(ref.key)?.source ?? null;
    case 'device':
      return { uri: ref.uri };
    case 'remote':
      return { uri: ref.url };
  }
}

/** Foto guardada (sin `source`) → foto con `source` resuelta; null si está corrupta. */
function hydratePhoto(raw: unknown): MyPhoto | null {
  if (!isObj(raw) || !isStr(raw.id) || !isRef(raw.ref)) return null;
  if (!isNum(raw.width) || !isNum(raw.height)) return null;
  if (!isStr(raw.mimeType) || !MIME_TYPES.has(raw.mimeType)) return null;
  if (!isStr(raw.processingStatus) || !PROCESSING.includes(raw.processingStatus)) return null;
  if (!isStr(raw.moderationStatus) || !MODERATION.includes(raw.moderationStatus)) return null;
  const source = resolveSource(raw.ref);
  if (source === null) return null;
  const focus =
    isObj(raw.focus) && isNum(raw.focus.x) && isNum(raw.focus.y)
      ? { x: raw.focus.x, y: raw.focus.y }
      : undefined;
  return {
    id: raw.id,
    ref: raw.ref,
    source,
    width: raw.width,
    height: raw.height,
    mimeType: raw.mimeType as PhotoMimeType,
    byteSize: isNum(raw.byteSize) ? raw.byteSize : null,
    processingStatus: raw.processingStatus as PhotoProcessingStatus,
    moderationStatus: raw.moderationStatus as PhotoModerationStatus,
    ...(focus ? { focus } : {}),
  };
}

/** Quita `source` (nunca se persiste: un módulo `require` no es serializable). */
function dehydratePhoto(photo: MyPhoto): Obj {
  return {
    id: photo.id,
    ref: photo.ref,
    width: photo.width,
    height: photo.height,
    mimeType: photo.mimeType,
    byteSize: photo.byteSize,
    processingStatus: photo.processingStatus,
    moderationStatus: photo.moderationStatus,
    ...(photo.focus ? { focus: photo.focus } : {}),
  };
}

const hydratePhotos = (raw: unknown): MyPhoto[] =>
  Array.isArray(raw) ? raw.flatMap((p) => hydratePhoto(p) ?? []) : [];

// ------------------------------------------------------------------------------ (de)serialize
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
  const strict = isObj(raw.strict) ? raw.strict : {};
  const prefs: SearchPreferences = {
    genders: strList(raw.genders, GENDER_IDS) as Gender[],
    ageMin: raw.ageMin,
    ageMax: raw.ageMax,
    maxDistanceKm: raw.maxDistanceKm,
    intents: strList(raw.intents, INTENT_IDS) as RelationshipIntent[],
    strict: {
      age: strict.age !== false,
      distance: strict.distance === true,
      intent: strict.intent === true,
    },
  };
  return validatePreferences(prefs).length === 0 ? prefs : null;
}

const optionalIntent = (v: unknown): RelationshipIntent | null =>
  isStr(v) && INTENT_IDS.has(v) ? (v as RelationshipIntent) : null;

/** Perfil guardado → `MyProfile`, o null si el JSON es corrupto, antiguo o no válido. */
function parseProfile(rawText: string | null, today: Date): MyProfile | null {
  if (!rawText) return null;
  try {
    const root: unknown = JSON.parse(rawText);
    if (!isObj(root) || root.v !== STORAGE_VERSION || !isObj(root.profile)) return null;
    const p = root.profile;
    if (!isObj(p.basics) || !isObj(p.about) || !isStr(p.updatedAt)) return null;
    const { basics, about } = p;
    if (!isStr(basics.firstName) || !isStr(basics.birthDate)) return null;
    const profile: MyProfile = {
      basics: {
        firstName: basics.firstName,
        birthDate: basics.birthDate,
        city: isStr(basics.city) ? basics.city : null,
        gender:
          isStr(basics.gender) && GENDER_IDS.has(basics.gender) ? (basics.gender as Gender) : null,
      },
      about: {
        bio: isStr(about.bio) ? about.bio : '',
        occupation: isStr(about.occupation) ? about.occupation : null,
        interests: strList(about.interests, INTEREST_IDS) as InterestId[],
        lifestyle: strList(about.lifestyle, LIFESTYLE_IDS) as LifestyleId[],
        traits: strList(about.traits, TRAIT_IDS) as TraitId[],
      },
      intent: optionalIntent(p.intent),
      prompts: parsePrompts(p.prompts),
      photos: hydratePhotos(p.photos),
      preferences: parsePreferences(p.preferences),
      updatedAt: p.updatedAt,
    };
    // Un perfil que ya no cumple las reglas se descarta antes que mostrar datos inválidos.
    return validateProfileInput(profile, today).length === 0 ? profile : null;
  } catch {
    return null;
  }
}

function serializeProfile(profile: MyProfile): string {
  return JSON.stringify({
    v: STORAGE_VERSION,
    profile: { ...profile, photos: profile.photos.map(dehydratePhoto) },
  });
}

function parseDraft(rawText: string | null): ProfileDraft | null {
  if (!rawText) return null;
  try {
    const root: unknown = JSON.parse(rawText);
    if (!isObj(root) || root.v !== STORAGE_VERSION || !isObj(root.draft)) return null;
    const d = root.draft;
    if (!isStr(d.step) || !WIZARD_STEPS.includes(d.step as WizardStepId)) return null;
    if (!isStr(d.updatedAt) || !isObj(d.values)) return null;
    const v = d.values;
    const base = emptyFormValues();
    const birth = isObj(v.birthDate) ? v.birthDate : {};
    const values: ProfileFormValues = {
      firstName: isStr(v.firstName) ? v.firstName : base.firstName,
      birthDate: {
        day: isStr(birth.day) ? birth.day : '',
        month: isStr(birth.month) ? birth.month : '',
        year: isStr(birth.year) ? birth.year : '',
      },
      city: isStr(v.city) ? v.city : base.city,
      gender: isStr(v.gender) && GENDER_IDS.has(v.gender) ? (v.gender as Gender) : null,
      photos: hydratePhotos(v.photos),
      bio: isStr(v.bio) ? v.bio : base.bio,
      occupation: isStr(v.occupation) ? v.occupation : base.occupation,
      interests: strList(v.interests, INTEREST_IDS) as InterestId[],
      lifestyle: strList(v.lifestyle, LIFESTYLE_IDS) as LifestyleId[],
      traits: strList(v.traits, TRAIT_IDS) as TraitId[],
      intent: optionalIntent(v.intent),
      prompts: parsePrompts(v.prompts),
      preferences: parsePreferences(v.preferences),
    };
    return { step: d.step as WizardStepId, values, updatedAt: d.updatedAt };
  } catch {
    return null;
  }
}

function serializeDraft(draft: ProfileDraft): string {
  return JSON.stringify({
    v: STORAGE_VERSION,
    draft: {
      ...draft,
      values: { ...draft.values, photos: draft.values.photos.map(dehydratePhoto) },
    },
  });
}

/**
 * Copia profunda de datos planos. `source` (imagen) se conserva por referencia: en web,
 * `require('*.webp')` es un objeto con métodos que `structuredClone` no admite (DataCloneError),
 * y la imagen es inmutable, así que no hace falta copiarla.
 */
function clone<T>(value: T): T {
  if (Array.isArray(value)) return value.map((item: unknown) => clone(item)) as T;
  if (value !== null && typeof value === 'object') {
    const out: Record<string, unknown> = {};
    for (const [key, item] of Object.entries(value)) {
      out[key] = key === 'source' ? item : clone(item);
    }
    return out as T;
  }
  return value;
}

// ------------------------------------------------------------------------------ repository
export function createMockMyProfileRepository(
  options: MockMyProfileOptions,
): MockMyProfileRepository {
  const { delay, persist } = options;
  const now = options.now ?? (() => new Date());

  // `undefined` = aún sin leer de AsyncStorage.
  let profile: MyProfile | null | undefined;
  let draft: ProfileDraft | null | undefined;

  const read = async (key: string): Promise<string | null> => {
    if (!persist) return null;
    try {
      return await AsyncStorage.getItem(key);
    } catch {
      return null;
    }
  };
  const write = async (key: string, value: string | null): Promise<void> => {
    if (!persist) return;
    try {
      if (value === null) await AsyncStorage.removeItem(key);
      else await AsyncStorage.setItem(key, value);
    } catch {
      // La persistencia de la demo es best-effort.
    }
  };

  const loadProfile = async (): Promise<MyProfile | null> => {
    if (profile === undefined) profile = parseProfile(await read(MY_PROFILE_STORAGE_KEY), now());
    return profile;
  };
  const loadDraft = async (): Promise<ProfileDraft | null> => {
    if (draft === undefined) draft = parseDraft(await read(PROFILE_DRAFT_STORAGE_KEY));
    return draft;
  };
  const commit = async (next: MyProfile): Promise<MyProfile> => {
    // Se guarda y se devuelve lo mismo que se leerá después (fotos corruptas fuera).
    profile = { ...next, photos: hydratePhotos(next.photos.map(dehydratePhoto)) };
    await write(MY_PROFILE_STORAGE_KEY, serializeProfile(profile));
    return clone(profile);
  };

  return {
    async getCatalog() {
      await delay();
      return cloneCatalog();
    },
    async getMyProfile() {
      await delay();
      const current = await loadProfile();
      return current ? clone(current) : null;
    },
    async saveProfile(input: MyProfileInput) {
      await delay();
      const errors = validateProfileInput(input, now());
      if (errors.length > 0) throw new ProfileValidationError(errors);
      const existing = await loadProfile();
      return commit({
        basics: {
          firstName: input.basics.firstName.trim(),
          birthDate: input.basics.birthDate.trim(),
          city: input.basics.city?.trim() || null,
          gender: input.basics.gender,
        },
        about: {
          bio: input.about.bio.trim(),
          occupation: input.about.occupation?.trim() || null,
          interests: [...input.about.interests],
          lifestyle: [...input.about.lifestyle],
          traits: [...input.about.traits],
        },
        intent: input.intent,
        prompts: input.prompts.map((p) => ({ ...p, answer: p.answer.trim() })),
        photos: input.photos,
        preferences: existing?.preferences ?? null,
        updatedAt: now().toISOString(),
      });
    },
    async updatePreferences(preferences) {
      await delay();
      const errors = validatePreferences(preferences);
      if (errors.length > 0) throw new ProfileValidationError(errors);
      const existing = await loadProfile();
      if (!existing) throw new Error('Create the profile before setting preferences.');
      return commit({
        ...existing,
        preferences: clone(preferences),
        updatedAt: now().toISOString(),
      });
    },
    async getDraft() {
      await delay();
      const current = await loadDraft();
      return current ? clone(current) : null;
    },
    async saveDraft(next) {
      await delay();
      draft = clone(next);
      await write(PROFILE_DRAFT_STORAGE_KEY, serializeDraft(draft));
    },
    async discardDraft() {
      await delay();
      draft = null;
      await write(PROFILE_DRAFT_STORAGE_KEY, null);
    },
    async listSamplePhotos() {
      await delay();
      const photos: MyPhoto[] = [];
      for (const [identity, list] of Object.entries(DEMO_PHOTOS)) {
        const first = list[0];
        if (!first) continue;
        const key = `${identity}/1`;
        photos.push({
          id: `sample-${key}`,
          ref: { kind: 'sample', key },
          source: first.source,
          width: first.width ?? FALLBACK_SIZE.width,
          height: first.height ?? FALLBACK_SIZE.height,
          mimeType: 'image/webp',
          byteSize: null,
          processingStatus: 'ready',
          moderationStatus: 'not_reviewed',
          ...(first.focus ? { focus: { ...first.focus } } : {}),
        });
        if (photos.length === SAMPLE_PHOTO_COUNT) break;
      }
      return photos;
    },
    async reset() {
      profile = null;
      draft = null;
      await write(MY_PROFILE_STORAGE_KEY, null);
      await write(PROFILE_DRAFT_STORAGE_KEY, null);
    },
  };
}
