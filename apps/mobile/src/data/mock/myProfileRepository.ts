import AsyncStorage from '@react-native-async-storage/async-storage';

import {
  GENDER_IDS,
  INTEREST_IDS,
  LIFESTYLE_IDS,
  MIME_TYPES,
  PROMPT_IDS,
  PROFILE_LIMITS,
  TRAIT_IDS,
  ProfileValidationError,
  cloneCatalog,
  emptyFormValues,
  isValidCrop,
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
  type PhotoCrop,
  type PhotoMimeType,
  type PhotoUploadInput,
  PhotoOperationError,
  type PhotoModerationStatus,
  type PhotoProcessingStatus,
  type ProfileDraft,
  type ProfileFormValues,
  type PromptId,
  type SearchPreferences,
  type TraitId,
  type WizardStepId,
} from '@/domain';

import type { StorageScope } from '@/domain/auth/types';

import type { MyProfileRepository } from '../repositories';
import { DEMO_SCOPE, scopedKey } from '../storageScope';
import { searchMockLocalities } from './localities';
import { DEMO_PHOTOS } from './photos.generated';

export const MY_PROFILE_STORAGE_KEY = 'demo.my-profile.v2';
export const PROFILE_DRAFT_STORAGE_KEY = 'demo.profile-draft.v2';
/** Claves de la versión anterior (con intención y «estricto»): solo se leen para migrar y se borran. */
export const LEGACY_MY_PROFILE_STORAGE_KEY = 'demo.my-profile.v1';
export const LEGACY_PROFILE_DRAFT_STORAGE_KEY = 'demo.profile-draft.v1';

const STORAGE_VERSION = 2;
const LEGACY_STORAGE_VERSION = 1;
const SAMPLE_PHOTO_COUNT = 8;
const FALLBACK_SIZE = { width: 960, height: 1280 };
const WIZARD_STEPS: readonly WizardStepId[] = [
  'basics',
  'photos',
  'about',
  'preferences',
  'prompts',
  'preview',
];
const PROCESSING: readonly string[] = ['pending_upload', 'processing', 'ready', 'failed'];
const MODERATION: readonly string[] = ['not_reviewed', 'approved', 'rejected'];

export interface MockMyProfileOptions {
  /** Ámbito de almacenamiento (por defecto demo). */
  scope?: StorageScope;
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

function parseCrop(raw: unknown, width: number, height: number): PhotoCrop | undefined {
  if (!isObj(raw) || !isNum(raw.x) || !isNum(raw.y) || !isNum(raw.width) || !isNum(raw.height)) {
    return undefined;
  }
  const crop: PhotoCrop = { x: raw.x, y: raw.y, width: raw.width, height: raw.height };
  return isValidCrop(crop, width, height) ? crop : undefined;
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
  // Un encuadre inválido se descarta (vuelve el encuadre por defecto): nunca se «arregla».
  const crop = parseCrop(raw.crop, raw.width, raw.height);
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
    ...(crop ? { crop } : {}),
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
    ...(photo.crop ? { crop: photo.crop } : {}),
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
  // `intents` y `strict` (versión anterior) se descartan; los géneros nunca se amplían y, sin
  // `anyGender` guardado, queda en `false` (nunca se interpreta «sin elegir» como «cualquiera»).
  const prefs: SearchPreferences = {
    genders: strList(raw.genders, GENDER_IDS) as Gender[],
    anyGender: raw.anyGender === true,
    ageMin: raw.ageMin,
    ageMax: raw.ageMax,
    maxDistanceKm: raw.maxDistanceKm,
  };
  return validatePreferences(prefs).length === 0 ? prefs : null;
}

/** Perfil guardado → `MyProfile`, o null si el JSON es corrupto, antiguo o no válido. */
function parseProfile(
  rawText: string | null,
  today: Date,
  version: number = STORAGE_VERSION,
): MyProfile | null {
  if (!rawText) return null;
  try {
    const root: unknown = JSON.parse(rawText);
    if (!isObj(root) || root.v !== version || !isObj(root.profile)) return null;
    const p = root.profile;
    if (!isObj(p.basics) || !isObj(p.about) || !isStr(p.updatedAt)) return null;
    const { basics, about } = p;
    if (!isStr(basics.firstName) || !isStr(basics.birthDate)) return null;
    const profile: MyProfile = {
      basics: {
        firstName: basics.firstName,
        birthDate: basics.birthDate,
        city: isStr(basics.city) ? basics.city : null,
        cityId: isStr(basics.cityId) ? basics.cityId : null,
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

function parseDraft(
  rawText: string | null,
  version: number = STORAGE_VERSION,
): ProfileDraft | null {
  if (!rawText) return null;
  try {
    const root: unknown = JSON.parse(rawText);
    if (!isObj(root) || root.v !== version || !isObj(root.draft)) return null;
    const d = root.draft;
    // El paso «Qué buscas» ya no existe: un borrador que se quedó ahí sigue en «preferences».
    const step = d.step === 'intent' ? 'preferences' : d.step;
    if (!isStr(step) || !WIZARD_STEPS.includes(step as WizardStepId)) return null;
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
      cityId: isStr(v.cityId) ? v.cityId : null,
      gender: isStr(v.gender) && GENDER_IDS.has(v.gender) ? (v.gender as Gender) : null,
      photos: hydratePhotos(v.photos),
      bio: isStr(v.bio) ? v.bio : base.bio,
      occupation: isStr(v.occupation) ? v.occupation : base.occupation,
      interests: strList(v.interests, INTEREST_IDS) as InterestId[],
      lifestyle: strList(v.lifestyle, LIFESTYLE_IDS) as LifestyleId[],
      traits: strList(v.traits, TRAIT_IDS) as TraitId[],
      prompts: parsePrompts(v.prompts),
      preferences: parsePreferences(v.preferences),
    };
    return { step: step as WizardStepId, values, updatedAt: d.updatedAt };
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
  const scope = options.scope ?? DEMO_SCOPE;
  const now = options.now ?? (() => new Date());

  // `undefined` = aún sin leer de AsyncStorage.
  let profile: MyProfile | null | undefined;
  let draft: ProfileDraft | null | undefined;

  const read = async (key: string): Promise<string | null> => {
    if (!persist) return null;
    try {
      return await AsyncStorage.getItem(scopedKey(scope, key));
    } catch {
      return null;
    }
  };
  const write = async (key: string, value: string | null): Promise<void> => {
    if (!persist) return;
    try {
      if (value === null) await AsyncStorage.removeItem(scopedKey(scope, key));
      else await AsyncStorage.setItem(scopedKey(scope, key), value);
    } catch {
      // La persistencia de la demo es best-effort.
    }
  };

  // Migración v1 → v2: si no hay datos v2 se lee la v1 (descartando intención y «estricto»), se
  // guarda como v2 y se borra la v1. Una v1 ilegible se deja intacta (no se destruye nada).
  const readProfile = async (): Promise<MyProfile | null> => {
    const current = await read(MY_PROFILE_STORAGE_KEY);
    if (current !== null) return parseProfile(current, now());
    const migrated = parseProfile(
      await read(LEGACY_MY_PROFILE_STORAGE_KEY),
      now(),
      LEGACY_STORAGE_VERSION,
    );
    if (migrated) {
      await write(MY_PROFILE_STORAGE_KEY, serializeProfile(migrated));
      await write(LEGACY_MY_PROFILE_STORAGE_KEY, null);
    }
    return migrated;
  };
  const readDraft = async (): Promise<ProfileDraft | null> => {
    const current = await read(PROFILE_DRAFT_STORAGE_KEY);
    if (current !== null) return parseDraft(current);
    const migrated = parseDraft(
      await read(LEGACY_PROFILE_DRAFT_STORAGE_KEY),
      LEGACY_STORAGE_VERSION,
    );
    if (migrated) {
      await write(PROFILE_DRAFT_STORAGE_KEY, serializeDraft(migrated));
      await write(LEGACY_PROFILE_DRAFT_STORAGE_KEY, null);
    }
    return migrated;
  };

  const loadProfile = async (): Promise<MyProfile | null> => {
    if (profile === undefined) profile = await readProfile();
    return profile;
  };
  const loadDraft = async (): Promise<ProfileDraft | null> => {
    if (draft === undefined) draft = await readDraft();
    return draft;
  };
  const commit = async (next: MyProfile): Promise<MyProfile> => {
    // Se guarda y se devuelve lo mismo que se leerá después (fotos corruptas fuera).
    profile = { ...next, photos: hydratePhotos(next.photos.map(dehydratePhoto)) };
    await write(MY_PROFILE_STORAGE_KEY, serializeProfile(profile));
    return clone(profile);
  };

  // Lista de trabajo de las operaciones de fotos (demo: locales; el formulario las guarda con el
  // perfil o el borrador). `undefined` = aún sin inicializar.
  let working: MyPhoto[] | undefined;
  let uploadCounter = 0;
  const loadWorking = async (): Promise<MyPhoto[]> => {
    if (working === undefined) {
      const current = await loadProfile();
      const pending = current ? null : await loadDraft();
      working = clone((current?.photos ?? pending?.values.photos ?? []) as MyPhoto[]);
    }
    return working;
  };

  return {
    source: 'mock',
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
          cityId: input.basics.cityId ?? null,
          gender: input.basics.gender,
        },
        about: {
          bio: input.about.bio.trim(),
          occupation: input.about.occupation?.trim() || null,
          interests: [...input.about.interests],
          lifestyle: [...input.about.lifestyle],
          traits: [...input.about.traits],
        },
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
    async searchLocalities(query) {
      await delay();
      return searchMockLocalities(query);
    },
    async listPhotos() {
      await delay();
      return clone(await loadWorking());
    },
    async uploadPhoto(input: PhotoUploadInput, options) {
      await delay();
      if (options?.signal?.aborted) throw new PhotoOperationError('cancelled');
      const list = await loadWorking();
      const replaceAt = input.replacesPhotoId
        ? list.findIndex((p) => p.id === input.replacesPhotoId)
        : -1;
      if (input.replacesPhotoId && replaceAt < 0) throw new PhotoOperationError('not_found');
      if (replaceAt < 0 && list.length >= PROFILE_LIMITS.photosMax) {
        throw new PhotoOperationError('photo_limit_reached');
      }
      uploadCounter += 1;
      const photo: MyPhoto = {
        id: `device-${input.clientUploadId}-${uploadCounter}`,
        ref: { kind: 'device', uri: input.uri },
        source: { uri: input.uri },
        width: input.width,
        height: input.height,
        mimeType: input.mimeType,
        byteSize: input.byteSize,
        processingStatus: 'ready',
        moderationStatus: 'not_reviewed',
        ...(input.crop ? { crop: { ...input.crop } } : {}),
      };
      options?.onProgress?.(1);
      working =
        replaceAt >= 0 ? list.map((p, i) => (i === replaceAt ? photo : p)) : [...list, photo];
      return clone(photo);
    },
    async updatePhotoCrop(photoId, crop) {
      await delay();
      const list = await loadWorking();
      const found = list.find((p) => p.id === photoId);
      if (!found) throw new PhotoOperationError('not_found');
      const next = { ...found, crop: { ...crop } };
      working = list.map((p) => (p.id === photoId ? next : p));
      return clone(next);
    },
    async reorderPhotos(photoIds) {
      await delay();
      const list = await loadWorking();
      const byId = new Map(list.map((p) => [p.id, p]));
      const ordered = photoIds.flatMap((id) => byId.get(id) ?? []);
      if (ordered.length !== list.length || new Set(photoIds).size !== list.length) {
        throw new PhotoOperationError('not_found');
      }
      working = ordered;
      return clone(ordered);
    },
    async deletePhoto(photoId) {
      await delay();
      const list = await loadWorking();
      if (!list.some((p) => p.id === photoId)) throw new PhotoOperationError('not_found');
      working = list.filter((p) => p.id !== photoId);
    },
    async reset() {
      profile = null;
      draft = null;
      working = undefined;
      await write(MY_PROFILE_STORAGE_KEY, null);
      await write(PROFILE_DRAFT_STORAGE_KEY, null);
      await write(LEGACY_MY_PROFILE_STORAGE_KEY, null);
      await write(LEGACY_PROFILE_DRAFT_STORAGE_KEY, null);
    },
  };
}
