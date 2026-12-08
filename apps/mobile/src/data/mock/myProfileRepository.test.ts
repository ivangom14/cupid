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
  MY_PROFILE_STORAGE_KEY,
  PROFILE_DRAFT_STORAGE_KEY,
  createMockMyProfileRepository,
} from './myProfileRepository';
import { DEMO_PHOTOS } from './photos.generated';

const NOW = new Date('2026-12-08T10:00:00.000Z');
const make = (persist = true) =>
  createMockMyProfileRepository({ delay: () => Promise.resolve(), persist, now: () => NOW });

const input: MyProfileInput = {
  basics: { firstName: ' Ana ', birthDate: '1995-06-15', city: 'Madrid', gender: 'woman' },
  about: {
    bio: 'Hola',
    occupation: null,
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
  intents: [],
  strict: { age: true, distance: false, intent: false },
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
    expect(catalog.intents.map((i) => i.id)).toContain('open_to_options');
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
    const again = await repo.saveProfile({ ...input, intent: 'friends_first' });
    expect(again.preferences).toEqual(prefs);
    expect(again.intent).toBe('friends_first');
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
    const raw = (await AsyncStorage.getItem(MY_PROFILE_STORAGE_KEY)) ?? '';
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
    const raw = (await AsyncStorage.getItem(MY_PROFILE_STORAGE_KEY)) ?? '';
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
    expect(await AsyncStorage.getItem(PROFILE_DRAFT_STORAGE_KEY)).toBeNull();
  });

  it('keeps draft photos by ref and never stores their source', async () => {
    const repo = make();
    const photo = input.photos[0];
    if (!photo) throw new Error('fixture');
    await repo.saveDraft({ ...draft, values: { ...draft.values, photos: [photo] } });
    const raw = (await AsyncStorage.getItem(PROFILE_DRAFT_STORAGE_KEY)) ?? '';
    expect(raw).not.toContain('"source"');
    expect((await make().getDraft())?.values.photos[0]?.source).toEqual({
      uri: 'file:///photo.jpg',
    });
  });

  it('discards corrupt, old or invalid stored data instead of crashing', async () => {
    const repo = make();
    for (const bad of ['{not json', '[]', '"x"', '{"v":0}', '{"v":1,"profile":{}}', 'null']) {
      await AsyncStorage.setItem(MY_PROFILE_STORAGE_KEY, bad);
      await AsyncStorage.setItem(PROFILE_DRAFT_STORAGE_KEY, bad);
      const fresh = make();
      expect(await fresh.getMyProfile()).toBeNull();
      expect(await fresh.getDraft()).toBeNull();
    }
    // Perfil que ya no cumple las reglas (p. ej. menor de edad tras editar el JSON).
    await make().saveProfile(input);
    const stored = JSON.parse((await AsyncStorage.getItem(MY_PROFILE_STORAGE_KEY)) ?? '{}');
    stored.profile.basics.birthDate = '2020-01-01';
    await AsyncStorage.setItem(MY_PROFILE_STORAGE_KEY, JSON.stringify(stored));
    expect(await make().getMyProfile()).toBeNull();
    expect(repo).toBeDefined();
  });

  it('drops photos whose sample no longer exists but keeps the rest', async () => {
    await make().saveProfile(input);
    const stored = JSON.parse((await AsyncStorage.getItem(MY_PROFILE_STORAGE_KEY)) ?? '{}');
    stored.profile.photos.push({
      ...stored.profile.photos[0],
      id: 'x',
      ref: { kind: 'sample', key: 'nadie/9' },
    });
    await AsyncStorage.setItem(MY_PROFILE_STORAGE_KEY, JSON.stringify(stored));
    expect((await make().getMyProfile())?.photos.map((p) => p.id)).toEqual(['device-1']);
  });

  it('does not touch AsyncStorage when persist is false', async () => {
    const repo = make(false);
    await repo.saveProfile(input);
    await repo.saveDraft(draft);
    expect(await AsyncStorage.getItem(MY_PROFILE_STORAGE_KEY)).toBeNull();
    expect(await AsyncStorage.getItem(PROFILE_DRAFT_STORAGE_KEY)).toBeNull();
    expect(await repo.getMyProfile()).not.toBeNull();
  });

  it('returns copies, not shared references', async () => {
    const repo = make();
    await repo.saveProfile(input);
    const a = await repo.getMyProfile();
    a?.about.interests.push('yoga');
    expect((await repo.getMyProfile())?.about.interests).toHaveLength(3);
  });
});

describe('demo.reset() also clears the own profile and draft', () => {
  it('removes both keys and the in-memory state', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    await repositories.me.saveProfile(input);
    await repositories.me.saveDraft(draft);
    expect(await AsyncStorage.getItem(MY_PROFILE_STORAGE_KEY)).not.toBeNull();
    expect(await AsyncStorage.getItem(PROFILE_DRAFT_STORAGE_KEY)).not.toBeNull();
    await repositories.demo?.reset();
    expect(await AsyncStorage.getItem(MY_PROFILE_STORAGE_KEY)).toBeNull();
    expect(await AsyncStorage.getItem(PROFILE_DRAFT_STORAGE_KEY)).toBeNull();
    expect(await repositories.me.getMyProfile()).toBeNull();
    expect(await repositories.me.getDraft()).toBeNull();
  });
});
