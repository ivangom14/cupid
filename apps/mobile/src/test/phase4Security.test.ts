// Revisión de seguridad independiente (subagente D, Fase 4): fugas entre cuentas, respuestas tardías,
// datos que salen del dispositivo y ámbito del almacenamiento local.
// Regresiones de la revisión D (F-09, F-10 corregidos): cada caso reproduce un fallo real ya resuelto.
import AsyncStorage from '@react-native-async-storage/async-storage';

import { createApiMyProfileRepository } from '@/data/api';
import { formToDraftValues } from '@/data/api/mappers';
import { createRepositories } from '@/data/createRepositories';
import { HttpClient } from '@/data/http/client';
import { clearScope, scopedKey } from '@/data/storageScope';
import { ScopeDisposedError, type MyProfileInput } from '@/domain/profile';
import { emptyFormValues } from '@/domain/profile/defaults';
import { createFakeApi, photoMeta } from '@/test/fakeApi';

const input: MyProfileInput = {
  basics: {
    firstName: 'Ana',
    birthDate: '1995-06-15',
    city: 'Madrid',
    cityId: '28079',
    gender: 'woman',
  },
  about: { bio: 'Hola', occupation: null, interests: ['running'], lifestyle: [], traits: [] },
  prompts: [],
  photos: [],
};

const make = () => {
  const api = createFakeApi();
  const repo = createApiMyProfileRepository(api.transport, { sleep: () => Promise.resolve() });
  return { api, repo };
};

describe('phase 4 security: stale responses and disposal', () => {
  it('a response that arrives after dispose is never delivered', async () => {
    const { api, repo } = make();
    const held = api.hold('GET /me/profile');
    const pending = repo.getMyProfile();
    repo.dispose();
    held.release();
    await expect(pending).rejects.toBeInstanceOf(ScopeDisposedError);
  });

  it('every operation refuses to start once disposed (no request is issued)', async () => {
    const { api, repo } = make();
    repo.dispose();
    const ops = [
      () => repo.getMyProfile(),
      () => repo.saveProfile(input),
      () => repo.listPhotos(),
      () => repo.getDraft(),
      () => repo.saveDraft({ step: 'basics', values: emptyFormValues(), updatedAt: 'x' }),
      () => repo.deletePhoto('p1'),
      () => repo.reorderPhotos(['p1']),
      () => repo.searchLocalities('ma'),
      () => repo.roles!.set({ cupid: true, seeking: false }),
    ];
    for (const op of ops) await expect(op()).rejects.toBeInstanceOf(ScopeDisposedError);
    expect(api.calls).toEqual([]);
  });

  it('F-09: a multi-step write does not keep issuing requests after dispose (they would carry the NEXT account token)', async () => {
    const { api, repo } = make();
    const held = api.hold('PATCH /me/profile');
    const pending = repo.saveProfile(input).catch(() => undefined);
    repo.dispose(); // logout / account switch while the PATCH is in flight
    held.release();
    await pending;
    // `reload` still fires GET /me/photos through the shared transport after the switch.
    expect(api.calls.filter((c) => c.method === 'GET')).toEqual([]);
  });

  it('createRepositories gives a new account fresh, empty repositories (no shared state)', async () => {
    const api = createFakeApi({ photos: [photoMeta('p1', 0)] });
    const a = createRepositories(
      { dataSource: 'mock' },
      { scope: { kind: 'account', accountId: 'a' }, transport: api.transport },
    );
    const other = createFakeApi();
    const b = createRepositories(
      { dataSource: 'mock' },
      { scope: { kind: 'account', accountId: 'b' }, transport: other.transport },
    );
    expect((await a.me.listPhotos()).map((p) => p.id)).toEqual(['p1']);
    expect(await b.me.listPhotos()).toEqual([]);
    expect(a.me.source).toBe('api');
    expect(b.me.source).toBe('api');
    expect(await b.cupid.getPairs({} as never)).toEqual({ items: [], nextCursor: null });
  });

  it('an API failure surfaces as an error: the mock is never used as a fallback', async () => {
    const { api, repo } = make();
    api.failNext('GET /me/profile', new Error('boom'));
    await expect(repo.getMyProfile()).rejects.toBeDefined();
    const sample = await repo.listSamplePhotos();
    expect(sample).toEqual([]);
  });
});

describe('phase 4 security: what leaves the device', () => {
  it('the profile PATCH never carries the birth date, ids, roles or computed state', async () => {
    const { api, repo } = make();
    await repo.saveProfile(input, { expectedVersion: 1 });
    const body = api.calls.find((c) => c.method === 'PATCH')!.body as Record<string, unknown>;
    expect(Object.keys(body).sort()).toEqual(['about', 'basics', 'expectedVersion', 'prompts']);
    expect(Object.keys(body.basics as object).sort()).toEqual(['cityId', 'firstName', 'gender']);
    expect(JSON.stringify(body)).not.toContain('1995-06-15');
  });

  it('draft values never include the birth date, photos or identifiers', () => {
    const values = formToDraftValues({
      ...emptyFormValues(),
      photos: [{ id: 'p1', uri: 'file:///secret.jpg' } as never],
    });
    expect(Object.keys(values).sort()).toEqual([
      'bio',
      'city',
      'cityId',
      'firstName',
      'gender',
      'interests',
      'lifestyle',
      'occupation',
      'preferences',
      'prompts',
      'traits',
    ]);
    expect(JSON.stringify(values)).not.toContain('secret.jpg');
  });

  it('uploads reserve with a byte size and never send the local file URI to the API', async () => {
    const { api, repo } = make();
    await repo.uploadPhoto({
      clientUploadId: '11111111-1111-4111-8111-111111111111',
      uri: 'file:///private/DCIM/IMG_0001.jpg',
      mimeType: 'image/jpeg',
      byteSize: 1000,
      width: 800,
      height: 1000,
      crop: { x: 0, y: 0, width: 0.8, height: 1 },
      replacesPhotoId: null,
    });
    expect(JSON.stringify(api.calls)).not.toContain('DCIM');
  });

  it('F-10: the bearer token is never sent to a host other than the API (absolute uploadPath)', async () => {
    const sent: { url: string; auth?: string }[] = [];
    class Xhr {
      headers: Record<string, string> = {};
      url = '';
      upload = { onprogress: null };
      onload: (() => void) | null = null;
      status = 200;
      responseText = '{}';
      open(_m: string, url: string) {
        this.url = url;
      }
      setRequestHeader(k: string, v: string) {
        this.headers[k] = v;
      }
      getResponseHeader() {
        return null;
      }
      send() {
        sent.push({ url: this.url, auth: this.headers.Authorization });
        setTimeout(() => this.onload?.(), 0);
      }
      abort() {}
    }
    const client = new HttpClient({
      baseUrl: 'https://api.example.test',
      platform: 'ios',
      fetchImpl: jest.fn(),
      xhrFactory: () => new Xhr() as unknown as XMLHttpRequest,
      readBlob: () => Promise.resolve({ size: 1 } as Blob),
    });
    await client
      .upload({
        path: 'https://evil.example/steal',
        uri: 'f',
        mimeType: 'image/jpeg',
        accessToken: 'SECRET-TOKEN',
      })
      .catch(() => undefined);
    expect(sent.filter((s) => s.url.startsWith('https://evil.example') && s.auth)).toEqual([]);
  });
});

describe('phase 4 security: local storage scope', () => {
  beforeEach(async () => {
    await AsyncStorage.clear();
  });

  it('clearing one scope never touches another account or the demo', async () => {
    const a = { kind: 'account', accountId: 'abc' } as const;
    const ab = { kind: 'account', accountId: 'abcd' } as const;
    const demo = { kind: 'demo' } as const;
    for (const s of [a, ab, demo]) await AsyncStorage.setItem(scopedKey(s, 'k'), 'v');
    await clearScope(a);
    expect(await AsyncStorage.getItem(scopedKey(a, 'k'))).toBeNull();
    expect(await AsyncStorage.getItem(scopedKey(ab, 'k'))).toBe('v');
    expect(await AsyncStorage.getItem(scopedKey(demo, 'k'))).toBe('v');
  });

  it('keys of different accounts and the demo never collide', () => {
    const keys = new Set([
      scopedKey({ kind: 'account', accountId: 'a' }, 'my-profile'),
      scopedKey({ kind: 'account', accountId: 'b' }, 'my-profile'),
      scopedKey({ kind: 'demo' }, 'my-profile'),
    ]);
    expect(keys.size).toBe(3);
  });
});
