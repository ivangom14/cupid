import { fixtureKey } from '@/data/mock/scope';
import AsyncStorage from '@react-native-async-storage/async-storage';

import {
  ProfileValidationError,
  emptyFormValues,
  type MyProfileInput,
  type ProfileDraft,
  type SearchPreferences,
} from '@/domain';

import { createMockRepositories } from './mockRepositories';
import {
  LEGACY_MY_PROFILE_STORAGE_KEY,
  LEGACY_PROFILE_DRAFT_STORAGE_KEY,
  MY_PROFILE_STORAGE_KEY,
  PROFILE_DRAFT_STORAGE_KEY,
  createMockMyProfileRepository,
} from './myProfileRepository';
import { DEMO_PHOTOS } from './photos.generated';

const NOW = new Date('2026-12-08T10:00:00.000Z');
const make = (persist = true) =>
  createMockMyProfileRepository({ delay: () => Promise.resolve(), persist, now: () => NOW });

const input: MyProfileInput = {
  basics: {
    firstName: ' Ana ',
    birthDate: '1995-06-15',
    city: 'Madrid',
    cityId: null,
    gender: 'woman',
  },
  about: {
    bio: 'Hola',
    occupation: null,
    interests: ['sport', 'reading', 'food'],
  },
  photos: [
    {
      id: 'device-1',
      ref: { kind: 'device', uri: 'file:///photo.jpg' },
      source: { uri: 'file:///photo.jpg' },
      width: 800,
      height: 1000,
      mimeType: 'image/jpeg',
      byteSize: 12345,
      processingStatus: 'ready',
      moderationStatus: 'not_reviewed',
    },
  ],
};

const prefs: SearchPreferences = {
  genders: ['man'],
  ageMin: 28,
  ageMax: 42,
  maxDistanceKm: 50,
  anyGender: false,
};

const draft: ProfileDraft = {
  step: 'about',
  values: { ...emptyFormValues(), firstName: 'Ana', bio: 'Borrador' },
  updatedAt: '2026-12-08T09:00:00.000Z',
};

beforeEach(async () => {
  await AsyncStorage.clear();
});

describe('MyProfileRepository (mock)', () => {
  it('returns null before a profile exists and serves the catalog', async () => {
    const repo = make();
    expect(await repo.getMyProfile()).toBeNull();
    const catalog = await repo.getCatalog();
    expect(catalog.limits.photosMax).toBe(6);
    expect(catalog).not.toHaveProperty('intents');
    expect(catalog.limits.distanceStepKm).toBe(5);
  });

  it('saves, trims and reads back, also from a fresh instance', async () => {
    const saved = await make().saveProfile(input);
    expect(saved.basics.firstName).toBe('Ana');
    expect(saved.updatedAt).toBe(NOW.toISOString());
    expect(saved.preferences).toBeNull();
    const reread = await make().getMyProfile();
    expect(reread).toEqual(saved);
  });

  it('keeps preferences when the profile is saved again', async () => {
    const repo = make();
    await repo.saveProfile(input);
    const withPrefs = await repo.updatePreferences(prefs);
    expect(withPrefs.preferences).toEqual(prefs);
    const again = await repo.saveProfile({ ...input, about: { ...input.about, bio: 'Nueva' } });
    expect(again.preferences).toEqual(prefs);
    expect(again.about.bio).toBe('Nueva');
    expect(again).not.toHaveProperty('intent');
  });

  it('rejects invalid preferences and preferences before the profile exists', async () => {
    const repo = make();
    await expect(repo.updatePreferences(prefs)).rejects.toThrow(/Create the profile/);
    await repo.saveProfile(input);
    await expect(repo.updatePreferences({ ...prefs, ageMin: 17 })).rejects.toMatchObject({
      errors: [{ field: 'preferences.ageMin', code: 'out_of_range' }],
    });
  });

  it('throws ProfileValidationError with field/code pairs', async () => {
    const repo = make();
    const bad = { ...input, basics: { ...input.basics, firstName: '', birthDate: '2999-01-01' } };
    const failure = await repo.saveProfile(bad).catch((e: unknown) => e);
    expect(failure).toBeInstanceOf(ProfileValidationError);
    expect((failure as ProfileValidationError).errors).toEqual([
      { field: 'basics.firstName', code: 'required' },
      { field: 'basics.birthDate', code: 'future_date' },
    ]);
    expect(await repo.getMyProfile()).toBeNull();
  });

  it('never persists `source`, only `ref`', async () => {
    await make().saveProfile(input);
    const raw = (await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))) ?? '';
    expect(raw).not.toContain('"source"');
    expect(raw).toContain('"ref"');
    const stored = JSON.parse(raw) as { profile: { photos: { ref: unknown }[] } };
    expect(stored.profile.photos[0]?.ref).toEqual({ kind: 'device', uri: 'file:///photo.jpg' });
  });

  it('rehydrates `source` from the ref (sample module and device uri)', async () => {
    const repo = make();
    const samples = await repo.listSamplePhotos();
    const sample = samples[0];
    if (!sample) throw new Error('expected sample photos');
    await repo.saveProfile({ ...input, photos: [sample, ...input.photos] });
    const reread = await make().getMyProfile();
    expect(reread?.photos).toHaveLength(2);
    const [first, second] = reread?.photos ?? [];
    expect(first?.source).toEqual(sample.source); // mismo módulo de DEMO_PHOTOS
    expect(second?.source).toEqual({ uri: 'file:///photo.jpg' });
    const raw = (await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))) ?? '';
    expect(raw).not.toContain('"source"');
  });

  it('lists 8 ready sample photos from several identities with stable ids', async () => {
    const samples = await make().listSamplePhotos();
    expect(samples).toHaveLength(8);
    expect(new Set(samples.map((s) => s.id)).size).toBe(8);
    const identities = new Set(
      samples.map((s) => (s.ref.kind === 'sample' ? s.ref.key.split('/')[0] : '')),
    );
    expect(identities.size).toBe(8);
    for (const s of samples) {
      expect(s.id).toBe(`sample-${s.ref.kind === 'sample' ? s.ref.key : ''}`);
      expect(s).toMatchObject({
        processingStatus: 'ready',
        moderationStatus: 'not_reviewed',
        mimeType: 'image/webp',
        byteSize: null,
      });
      expect(s.width).toBeGreaterThan(0);
      if (s.ref.kind === 'sample') {
        const [identity] = s.ref.key.split('/');
        expect(DEMO_PHOTOS[identity ?? '']?.[0]?.source).toEqual(s.source);
      }
    }
    expect((await make().listSamplePhotos()).map((s) => s.id)).toEqual(samples.map((s) => s.id));
  });

  it('saves, recovers and discards the draft', async () => {
    const repo = make();
    expect(await repo.getDraft()).toBeNull();
    await repo.saveDraft(draft);
    expect(await make().getDraft()).toEqual(draft);
    await repo.discardDraft();
    expect(await repo.getDraft()).toBeNull();
    expect(await AsyncStorage.getItem(fixtureKey(PROFILE_DRAFT_STORAGE_KEY))).toBeNull();
  });

  it('keeps draft photos by ref and never stores their source', async () => {
    const repo = make();
    const photo = input.photos[0];
    if (!photo) throw new Error('fixture');
    await repo.saveDraft({ ...draft, values: { ...draft.values, photos: [photo] } });
    const raw = (await AsyncStorage.getItem(fixtureKey(PROFILE_DRAFT_STORAGE_KEY))) ?? '';
    expect(raw).not.toContain('"source"');
    expect((await make().getDraft())?.values.photos[0]?.source).toEqual({
      uri: 'file:///photo.jpg',
    });
  });

  it('discards corrupt, old or invalid stored data instead of crashing', async () => {
    const repo = make();
    for (const bad of ['{not json', '[]', '"x"', '{"v":0}', '{"v":1,"profile":{}}', 'null']) {
      await AsyncStorage.setItem(fixtureKey(MY_PROFILE_STORAGE_KEY), bad);
      await AsyncStorage.setItem(fixtureKey(PROFILE_DRAFT_STORAGE_KEY), bad);
      const fresh = make();
      expect(await fresh.getMyProfile()).toBeNull();
      expect(await fresh.getDraft()).toBeNull();
    }
    // Perfil que ya no cumple las reglas (p. ej. menor de edad tras editar el JSON).
    await make().saveProfile(input);
    const stored = JSON.parse(
      (await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))) ?? '{}',
    );
    stored.profile.basics.birthDate = '2020-01-01';
    await AsyncStorage.setItem(fixtureKey(MY_PROFILE_STORAGE_KEY), JSON.stringify(stored));
    expect(await make().getMyProfile()).toBeNull();
    expect(repo).toBeDefined();
  });

  it('drops photos whose sample no longer exists but keeps the rest', async () => {
    await make().saveProfile(input);
    const stored = JSON.parse(
      (await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))) ?? '{}',
    );
    stored.profile.photos.push({
      ...stored.profile.photos[0],
      id: 'x',
      ref: { kind: 'sample', key: 'nadie/9' },
    });
    await AsyncStorage.setItem(fixtureKey(MY_PROFILE_STORAGE_KEY), JSON.stringify(stored));
    expect((await make().getMyProfile())?.photos.map((p) => p.id)).toEqual(['device-1']);
  });

  it('does not touch AsyncStorage when persist is false', async () => {
    const repo = make(false);
    await repo.saveProfile(input);
    await repo.saveDraft(draft);
    expect(await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))).toBeNull();
    expect(await AsyncStorage.getItem(fixtureKey(PROFILE_DRAFT_STORAGE_KEY))).toBeNull();
    expect(await repo.getMyProfile()).not.toBeNull();
  });

  it('returns copies, not shared references', async () => {
    const repo = make();
    await repo.saveProfile(input);
    const a = await repo.getMyProfile();
    a?.about.interests.push('plans');
    expect((await repo.getMyProfile())?.about.interests).toHaveLength(3);
  });
});

describe('testReset() also clears the own profile and draft', () => {
  it('removes both keys and the in-memory state', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    await repositories.me.saveProfile(input);
    await repositories.me.saveDraft(draft);
    expect(await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))).not.toBeNull();
    expect(await AsyncStorage.getItem(fixtureKey(PROFILE_DRAFT_STORAGE_KEY))).not.toBeNull();
    await repositories.testReset?.reset();
    expect(await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))).toBeNull();
    expect(await AsyncStorage.getItem(fixtureKey(PROFILE_DRAFT_STORAGE_KEY))).toBeNull();
    expect(await repositories.me.getMyProfile()).toBeNull();
    expect(await repositories.me.getDraft()).toBeNull();
  });
});

describe('photo crop', () => {
  const crop = { x: 0, y: 0, width: 1, height: 1 }; // 4:5 sobre 800x1000
  const photo = (): MyProfileInput['photos'][number] => ({ ...input.photos[0]!, crop });

  it('saves and reads back the crop, also from a fresh instance, as metadata only', async () => {
    const saved = await make().saveProfile({ ...input, photos: [photo()] });
    expect(saved.photos[0]?.crop).toEqual(crop);
    expect((await make().getMyProfile())?.photos[0]?.crop).toEqual(crop);
    const raw = (await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))) ?? '';
    expect(JSON.parse(raw).profile.photos[0].crop).toEqual(crop);
    expect(JSON.parse(raw).profile.photos[0]).toMatchObject({ width: 800, height: 1000 });
  });

  it('keeps the crop in the draft and omits it when absent', async () => {
    await make().saveDraft({ ...draft, values: { ...draft.values, photos: [photo()] } });
    expect((await make().getDraft())?.values.photos[0]?.crop).toEqual(crop);
    await make().saveProfile(input);
    expect((await make().getMyProfile())?.photos[0]).not.toHaveProperty('crop');
  });

  it('rejects an invalid crop on save', async () => {
    const bad = { ...photo(), crop: { x: 0, y: 0, width: 1, height: 0.5 } };
    await expect(make().saveProfile({ ...input, photos: [bad] })).rejects.toMatchObject({
      errors: [{ field: 'photos[0].crop', code: 'invalid_crop' }],
    });
  });

  it('drops a stored crop that is no longer valid (back to the default framing)', async () => {
    await make().saveProfile({ ...input, photos: [photo()] });
    const stored = JSON.parse(
      (await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))) ?? '{}',
    );
    stored.profile.photos[0].crop = { x: 0.5, y: 0, width: 1, height: 1 };
    await AsyncStorage.setItem(fixtureKey(MY_PROFILE_STORAGE_KEY), JSON.stringify(stored));
    const reread = await make().getMyProfile();
    expect(reread?.photos).toHaveLength(1);
    expect(reread?.photos[0]).not.toHaveProperty('crop');
  });
});

describe('migration v1 -> v2', () => {
  // Un perfil v1 real: con intención, `intents` y `strict`, sin `anyGender` ni encuadre.
  const v1Profile = () => ({
    v: 1,
    profile: {
      basics: {
        firstName: 'Ana',
        birthDate: '1995-06-15',
        city: 'Madrid',
        cityId: null,
        gender: 'woman',
      },
      about: {
        bio: 'Hola',
        occupation: 'Diseñadora',
        interests: ['running', 'books', 'wine'],
        lifestyle: ['early_bird'],
        traits: ['calm'],
      },
      intent: 'long_term',
      prompts: [{ questionId: 'sunday', answer: 'Paseo' }],
      photos: [
        {
          id: 'device-1',
          ref: { kind: 'device', uri: 'file:///photo.jpg' },
          width: 800,
          height: 1000,
          mimeType: 'image/jpeg',
          byteSize: 12345,
          processingStatus: 'ready',
          moderationStatus: 'not_reviewed',
          focus: { x: 0.4, y: 0.3 },
        },
      ],
      preferences: {
        genders: ['man', 'nonbinary'],
        ageMin: 28,
        ageMax: 42,
        maxDistanceKm: 25,
        intents: ['long_term', 'friends_first'],
        strict: { age: true, distance: true, intent: true },
      },
      updatedAt: '2026-12-01T10:00:00.000Z',
    },
  });
  const v1Draft = (step: string) => ({
    v: 1,
    draft: {
      step,
      values: {
        firstName: 'Ana',
        birthDate: { day: '15', month: '6', year: '1995' },
        city: 'Madrid',
        cityId: null,
        gender: 'woman',
        photos: [],
        bio: 'Borrador',
        occupation: '',
        interests: ['books'],
        lifestyle: [],
        traits: [],
        intent: 'long_term_open',
        prompts: [],
        preferences: {
          genders: [],
          ageMin: 20,
          ageMax: 30,
          maxDistanceKm: 10,
          intents: ['long_term'],
          strict: { age: false, distance: false, intent: true },
        },
      },
      updatedAt: '2026-12-01T09:00:00.000Z',
    },
  });
  const putV1 = (key: string, value: unknown) =>
    AsyncStorage.setItem(fixtureKey(key), JSON.stringify(value));

  it('migrates a real v1 profile: drops intent/intents/strict, anyGender=false, keeps the rest', async () => {
    await putV1(LEGACY_MY_PROFILE_STORAGE_KEY, v1Profile());
    const migrated = await make().getMyProfile();
    expect(migrated).not.toBeNull();
    expect(migrated).not.toHaveProperty('intent');
    expect(migrated?.preferences).toEqual({
      genders: ['man', 'nonbinary'], // nunca se amplían
      anyGender: false,
      ageMin: 28,
      ageMax: 42,
      maxDistanceKm: 25, // sin cambios
    });
    expect(migrated?.basics).toEqual({
      firstName: 'Ana',
      birthDate: '1995-06-15',
      city: 'Madrid',
      cityId: null,
      gender: 'woman',
    });
    expect(migrated?.about.occupation).toBe('Diseñadora');
    // Los intereses antiguos se traducen; estilo de vida, rasgos y preguntas se descartan.
    expect(migrated?.about).toEqual({
      bio: 'Hola',
      occupation: 'Diseñadora',
      interests: ['sport', 'reading', 'food'],
    });
    expect(migrated).not.toHaveProperty('prompts');
    expect(migrated?.updatedAt).toBe('2026-12-01T10:00:00.000Z');
    expect(migrated?.photos).toHaveLength(1);
    expect(migrated?.photos[0]).toMatchObject({
      id: 'device-1',
      source: { uri: 'file:///photo.jpg' },
      focus: { x: 0.4, y: 0.3 },
    });
    expect(migrated?.photos[0]).not.toHaveProperty('crop');
  });

  it('writes v2, deletes v1 and never leaves intent or strict in storage', async () => {
    await putV1(LEGACY_MY_PROFILE_STORAGE_KEY, v1Profile());
    await make().getMyProfile();
    expect(await AsyncStorage.getItem(fixtureKey(LEGACY_MY_PROFILE_STORAGE_KEY))).toBeNull();
    const raw = (await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))) ?? '';
    expect(JSON.parse(raw).v).toBe(2);
    expect(raw).not.toMatch(/intent|strict|long_term|friends_first/);
    // Un segundo arranque lee ya la v2 y obtiene lo mismo.
    expect(await make().getMyProfile()).toEqual(await make().getMyProfile());
  });

  it('prefers v2 over v1 and leaves v1 alone in that case', async () => {
    await make().saveProfile({ ...input, basics: { ...input.basics, firstName: 'Nueva' } });
    await putV1(LEGACY_MY_PROFILE_STORAGE_KEY, v1Profile());
    expect((await make().getMyProfile())?.basics.firstName).toBe('Nueva');
  });

  it('migrates the draft: step intent -> preferences, intent and strict dropped', async () => {
    await putV1(LEGACY_PROFILE_DRAFT_STORAGE_KEY, v1Draft('intent'));
    const migrated = await make().getDraft();
    expect(migrated?.step).toBe('preferences');
    expect(migrated?.values).not.toHaveProperty('intent');
    expect(migrated?.values.firstName).toBe('Ana');
    expect(migrated?.values.birthDate).toEqual({ day: '15', month: '6', year: '1995' });
    expect(migrated?.values.interests).toEqual(['reading']);
    expect(migrated?.values).not.toHaveProperty('lifestyle');
    expect(migrated?.values).not.toHaveProperty('prompts');
    expect(migrated?.values.preferences).toEqual({
      genders: [], // sigue sin elegir: nunca «cualquiera»
      anyGender: false,
      ageMin: 20,
      ageMax: 30,
      maxDistanceKm: 10,
    });
    expect(await AsyncStorage.getItem(fixtureKey(LEGACY_PROFILE_DRAFT_STORAGE_KEY))).toBeNull();
    const raw = (await AsyncStorage.getItem(fixtureKey(PROFILE_DRAFT_STORAGE_KEY))) ?? '';
    expect(JSON.parse(raw).v).toBe(2);
    expect(raw).not.toMatch(/intent|strict|long_term/);
  });

  it('moves a draft left on the removed «prompts» step to the preview', async () => {
    await putV1(LEGACY_PROFILE_DRAFT_STORAGE_KEY, v1Draft('prompts'));
    expect((await make().getDraft())?.step).toBe('preview');
  });

  it('keeps other v1 draft steps as they are', async () => {
    await putV1(LEGACY_PROFILE_DRAFT_STORAGE_KEY, v1Draft('about'));
    expect((await make().getDraft())?.step).toBe('about');
  });

  it('loads a v2 profile saved with removed fields and more than five old interests', async () => {
    const old = v1Profile();
    old.v = 2;
    old.profile.about.interests = [
      'running',
      'cycling',
      'books',
      'dogs',
      'nope',
      'wine',
      'live_music',
      'travel',
      'hiking',
      'museums',
    ];
    await putV1(MY_PROFILE_STORAGE_KEY, old);
    const loaded = await make().getMyProfile();
    expect(loaded?.about.interests).toEqual(['sport', 'reading', 'food', 'music', 'travel']);
    expect(loaded).not.toHaveProperty('prompts');
  });

  it('does not migrate (and does not destroy) an unreadable v1', async () => {
    await AsyncStorage.setItem(fixtureKey(LEGACY_MY_PROFILE_STORAGE_KEY), '{not json');
    await AsyncStorage.setItem(fixtureKey(LEGACY_PROFILE_DRAFT_STORAGE_KEY), '{not json');
    const repo = make();
    expect(await repo.getMyProfile()).toBeNull();
    expect(await repo.getDraft()).toBeNull();
    expect(await AsyncStorage.getItem(fixtureKey(LEGACY_MY_PROFILE_STORAGE_KEY))).toBe('{not json');
    expect(await AsyncStorage.getItem(fixtureKey(MY_PROFILE_STORAGE_KEY))).toBeNull();
  });

  it('does not read v1 when persistence is off, and reset() also clears v1', async () => {
    await putV1(LEGACY_MY_PROFILE_STORAGE_KEY, v1Profile());
    expect(await make(false).getMyProfile()).toBeNull();
    const repo = make();
    await repo.reset();
    expect(await AsyncStorage.getItem(fixtureKey(LEGACY_MY_PROFILE_STORAGE_KEY))).toBeNull();
    expect(await make().getMyProfile()).toBeNull();
  });
});
