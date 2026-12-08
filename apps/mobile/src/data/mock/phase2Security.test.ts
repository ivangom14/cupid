import fs from 'node:fs';
import path from 'node:path';

import AsyncStorage from '@react-native-async-storage/async-storage';

import {
  computeCompleteness,
  emptyFormValues,
  roleFlags,
  toPublicProfile,
  type MyProfile,
  type SearchPreferences,
} from '@/domain';

import { identities, me, pairs, recommendations } from './fixtures';
import { createMockRepositories } from './mockRepositories';
import { MY_PROFILE_STORAGE_KEY, PROFILE_DRAFT_STORAGE_KEY } from './myProfileRepository';

const SRC = path.resolve(__dirname, '../..');
const NOW = '2026-12-08';

const prefs: SearchPreferences = {
  genders: ['man'],
  ageMin: 28,
  ageMax: 42,
  maxDistanceKm: 50,
  intents: ['long_term'],
  strict: { age: true, distance: false, intent: false },
};

function ownProfile(): MyProfile {
  return {
    basics: { firstName: 'Zoe', birthDate: '1994-03-21', city: 'Ciudadzeta', gender: 'nonbinary' },
    about: { bio: 'Bio propia', occupation: null, interests: ['books'], lifestyle: [], traits: [] },
    intent: 'long_term',
    prompts: [],
    photos: [
      {
        id: 'device-1',
        ref: { kind: 'device', uri: 'file:///x.jpg' },
        source: { uri: 'file:///x.jpg' },
        width: 800,
        height: 1000,
        mimeType: 'image/jpeg',
        byteSize: 1000,
        processingStatus: 'ready',
        moderationStatus: 'not_reviewed',
      },
    ],
    preferences: prefs,
    updatedAt: '2026-12-08T10:00:00.000Z',
  };
}

function keysDeep(node: unknown): string[] {
  if (Array.isArray(node)) return node.flatMap(keysDeep);
  if (typeof node === 'object' && node !== null) {
    return Object.entries(node).flatMap(([k, v]) => [k, ...keysDeep(v)]);
  }
  return [];
}

function walk(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    return entry.isDirectory() ? walk(full) : [full];
  });
}

beforeEach(async () => {
  await AsyncStorage.clear();
});

describe('own profile never mixes with the synthetic catalog', () => {
  it('saving a profile leaves identities, recommendations, pairs and `me` untouched', async () => {
    const before = JSON.stringify({ identities, recommendations, pairs, me });
    const repositories = createMockRepositories({ latencyMs: 0 });
    const { preferences, updatedAt, ...input } = ownProfile();
    void updatedAt;
    await repositories.me.saveProfile(input);
    await repositories.me.updatePreferences(preferences as SearchPreferences);
    expect(JSON.stringify({ identities, recommendations, pairs, me })).toBe(before);
    expect(identities.every((i) => i.isSynthetic)).toBe(true);
  });

  it('the public view is not synthetic and its id does not belong to any catalog identity', () => {
    const view = toPublicProfile(ownProfile(), NOW);
    expect(view.isSynthetic).toBe(false);
    expect(identities.map((i) => i.id)).not.toContain(view.id);
    expect(identities.map((i) => i.displayName)).not.toContain('Zoe');
  });

  it('the stored profile is not labelled synthetic and holds no catalog ids', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const { preferences, updatedAt, ...input } = ownProfile();
    void updatedAt;
    void preferences;
    await repositories.me.saveProfile(input);
    const raw = (await AsyncStorage.getItem(MY_PROFILE_STORAGE_KEY)) ?? '';
    expect(raw).not.toMatch(/isSynthetic/);
    for (const identity of identities) expect(raw).not.toContain(`"${identity.id}"`);
  });

  it('demo.reset() removes profile and draft from memory and storage', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const { preferences, updatedAt, ...input } = ownProfile();
    void updatedAt;
    void preferences;
    await repositories.me.saveProfile(input);
    await repositories.me.saveDraft({
      step: 'about',
      values: {
        firstName: 'Zoe',
        birthDate: { day: '', month: '', year: '' },
        city: '',
        gender: null,
        photos: [],
        bio: 'borrador',
        occupation: '',
        interests: [],
        lifestyle: [],
        traits: [],
        intent: null,
        prompts: [],
        preferences: null,
      },
      updatedAt: '2026-12-08T10:00:00.000Z',
    });
    await repositories.demo?.reset();
    expect(await repositories.me.getMyProfile()).toBeNull();
    expect(await repositories.me.getDraft()).toBeNull();
    expect(await AsyncStorage.getItem(MY_PROFILE_STORAGE_KEY)).toBeNull();
    expect(await AsyncStorage.getItem(PROFILE_DRAFT_STORAGE_KEY)).toBeNull();
  });

  it('refuses to serve any mock repository (me included) in production', () => {
    expect(() => createMockRepositories({ latencyMs: 0, env: { appEnv: 'production' } })).toThrow(
      /production/,
    );
  });
});

describe('public vs private separation', () => {
  it('the public view exposes none of the private keys or values, at any depth', () => {
    const view = toPublicProfile(ownProfile(), NOW);
    const forbidden =
      /^(birthDate|birth|gender|preferences|completeness|roles|ageMin|ageMax|maxDistanceKm|strict|mimeType|byteSize|ref|processingStatus|moderationStatus)$/i;
    expect(keysDeep(view).filter((k) => forbidden.test(k))).toEqual([]);
    const json = JSON.stringify(view);
    for (const secret of ['1994', '03-21', 'nonbinary']) {
      expect(json).not.toContain(secret);
    }
    expect(view.age).toBe(32);
  });

  it('own profile data never leaks into Cupido or «Para ti» repositories', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    const { preferences, updatedAt, ...input } = ownProfile();
    void updatedAt;
    await repositories.me.saveProfile(input);
    await repositories.me.updatePreferences(preferences as SearchPreferences);
    // nada de lo que sirven los repositorios de Cupido / Para ti contiene datos del perfil propio
    const page = await repositories.cupid.getPairs();
    const recs = await repositories.recommendations.list();
    const dump = JSON.stringify([page, recs]);
    for (const secret of ['Zoe', 'Ciudadzeta', 'nonbinary', '1994-03-21']) {
      expect(dump).not.toContain(secret);
    }
  });
});

describe('independent roles', () => {
  const base = ownProfile();
  const minimal = {
    ...base,
    basics: { firstName: 'Zoe', birthDate: '1994-03-21', city: null, gender: null },
    intent: null,
    photos: [],
    preferences: null,
  };

  it('Cupid-only needs only name and birth date: no photos, city, gender, intent or preferences', () => {
    const c = computeCompleteness(minimal, roleFlags(['cupid']), NOW);
    expect(c.cupidReady).toBe(true);
    expect(c.missingRequired).toEqual([]);
  });

  it('turning on «Busco pareja» (alone or with Cupid) lists what is missing', () => {
    for (const roles of [['candidate'], ['cupid', 'candidate']] as const) {
      const c = computeCompleteness(minimal, roleFlags(roles), NOW);
      expect(c.seekingReady).toBe(false);
      expect(c.missingRequired).toEqual([
        'city',
        'gender',
        'photo',
        'intent',
        'preference_genders',
      ]);
    }
  });

  it('seeking-only is a valid role set and does not require Cupid', () => {
    expect(roleFlags(['candidate'])).toEqual({ cupid: false, seeking: true });
    const c = computeCompleteness(base, roleFlags(['candidate']), NOW);
    expect(c.seekingReady).toBe(true);
    expect(c.missingRequired).toEqual([]);
  });
});

describe('profile code never sends data anywhere', () => {
  const files = [
    ...walk(path.join(SRC, 'domain/profile')),
    ...walk(path.join(SRC, 'features/profile')),
    ...walk(path.join(SRC, 'features/profile-editor')),
    ...walk(path.join(SRC, 'features/profile-photos')),
    path.join(SRC, 'data/mock/myProfileRepository.ts'),
  ].filter((f) => /\.(ts|tsx)$/.test(f) && !/\.test\.(ts|tsx)$/.test(f));

  it('has no network or upload primitives and no hard-coded external hosts', () => {
    expect(files.length).toBeGreaterThan(10);
    const offenders = files.filter((f) => {
      const code = fs.readFileSync(f, 'utf8');
      return /\bfetch\s*\(|XMLHttpRequest|WebSocket|uploadAsync|sendBeacon|https?:\/\//.test(code);
    });
    expect(offenders.map((f) => path.relative(SRC, f))).toEqual([]);
  });

  it('the device picker disables EXIF', () => {
    const code = fs.readFileSync(path.join(SRC, 'features/profile-photos/photoSources.ts'), 'utf8');
    expect(code).toMatch(/exif:\s*false/);
    expect(code).not.toMatch(/base64:\s*true|exif:\s*true/);
  });
});

describe('web image sources (regression D-2)', () => {
  // En web, `require('x.webp')` devuelve un objeto con una función `toString`: `structuredClone`
  // lanza DataCloneError. Debe poder guardarse y recuperarse un perfil / borrador con esas fotos.
  const webSource = {
    uri: '/assets/x.webp',
    width: 960,
    height: 1280,
    toString() {
      return this.uri;
    },
  };
  const withWebSource = () => {
    const p = ownProfile();
    return { ...p, photos: p.photos.map((ph) => ({ ...ph, source: webSource })) };
  };

  // Regresión D-2: en web `require('*.webp')` es un objeto con métodos (no clonable con structuredClone).
  it('saves and reads a draft whose photos have a web asset source', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    const { photos } = withWebSource();
    await repositories.me.saveDraft({
      step: 'photos',
      values: { ...emptyFormValues(), firstName: 'Zoe', photos },
      updatedAt: '2026-12-08T10:00:00.000Z',
    });
    const draft = await repositories.me.getDraft();
    expect(draft?.values.photos[0]?.source).toBe(webSource);
  });

  it('saves and reads a profile whose photos have a web asset source', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    const { updatedAt: _updatedAt, preferences: _preferences, ...input } = withWebSource();
    const saved = await repositories.me.saveProfile(input);
    expect(saved.photos).toHaveLength(input.photos.length);
    const read = await repositories.me.getMyProfile();
    expect(read?.photos.map((p) => p.id)).toEqual(input.photos.map((p) => p.id));
  });
});
