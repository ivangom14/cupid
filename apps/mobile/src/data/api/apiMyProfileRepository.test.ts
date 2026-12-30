import { AuthError } from '@/domain/auth/types';
import {
  ConnectionError,
  ConsentRequiredError,
  PhotoOperationError,
  ProfileValidationError,
  ScopeDisposedError,
  VersionConflictError,
  type MyProfileInput,
  type PhotoUploadInput,
} from '@/domain/profile';
import { BASE, apiError, createFakeApi, emptyProfile, photoMeta } from '@/test/fakeApi';

import { createApiMyProfileRepository } from './apiMyProfileRepository';

const input: MyProfileInput = {
  basics: {
    firstName: ' Ana ',
    birthDate: '1995-06-15',
    city: 'Madrid',
    cityId: '28079',
    gender: 'woman',
  },
  about: {
    bio: ' Hola ',
    occupation: null,
    interests: ['sport', 'reading', 'food'],
  },
  photos: [],
};

const upload = (over: Partial<PhotoUploadInput> = {}): PhotoUploadInput => ({
  clientUploadId: '11111111-1111-4111-8111-111111111111',
  uri: 'file:///x.jpg',
  mimeType: 'image/jpeg',
  byteSize: null,
  width: 800,
  height: 1000,
  crop: { x: 0, y: 0, width: 0.8, height: 1 },
  replacesPhotoId: null,
  ...over,
});

const make = (setup: Parameters<typeof createFakeApi>[0] = {}) => {
  const api = createFakeApi(setup);
  const repo = createApiMyProfileRepository(api.transport, { sleep: () => Promise.resolve() });
  return { api, repo };
};

describe('api repository: profile', () => {
  it('not_started means null (no profile yet)', async () => {
    const { repo } = make();
    expect(await repo.getMyProfile()).toBeNull();
    expect(repo.source).toBe('api');
  });

  it('reads profile and photos in parallel and maps PhotoMeta to MyPhoto with absolute URLs', async () => {
    const { api, repo } = make({
      profile: emptyProfile({
        profileStatus: 'incomplete',
        version: 4,
        basics: {
          birthDate: '1995-06-15',
          city: { id: '28079', name: 'Madrid', province: 'Madrid' },
          firstName: 'Ana',
          gender: 'woman',
        },
        preferences: {
          ageMin: 25,
          ageMax: 40,
          anyGender: false,
          genders: ['man'],
          maxDistanceKm: 50,
          version: 7,
        },
      }),
      photos: [photoMeta('p1', 0, { crop: { x: 0.1, y: 0, width: 0.8, height: 1 } })],
    });
    const mine = await repo.getMyProfile();
    expect(api.calls.map((c) => `${c.method} ${c.path}`).sort()).toEqual([
      'GET /me/photos',
      'GET /me/profile',
    ]);
    expect(mine?.basics).toMatchObject({
      firstName: 'Ana',
      city: 'Madrid',
      cityId: '28079',
      birthDate: '1995-06-15',
    });
    expect(mine?.version).toBe(4);
    expect(mine?.preferencesVersion).toBe(7);
    expect(mine?.preferences).not.toHaveProperty('version');
    const photo = mine?.photos[0];
    expect(photo?.ref).toEqual({
      kind: 'remote',
      url: `${BASE}/api/v1/media/photos/p1/full?exp=1&sig=a`,
      thumbUrl: `${BASE}/api/v1/media/photos/p1/thumb?exp=1&sig=a`,
      urlsExpireAt: '2026-12-10T16:00:00.000Z',
    });
    expect(photo?.source).toEqual({ uri: `${BASE}/api/v1/media/photos/p1/full?exp=1&sig=a` });
    expect(photo?.crop).toEqual({ x: 0.1, y: 0, width: 0.8, height: 1 });
    expect(photo?.width).toBe(960);
  });

  it('saveProfile sends PATCH with cityId, no birth date and expectedVersion; keeps server eligibility', async () => {
    const { api, repo } = make();
    const saved = await repo.saveProfile(input, { expectedVersion: 1 });
    const call = api.calls.find((c) => c.method === 'PATCH');
    expect(call?.path).toBe('/me/profile');
    const body = call?.body as Record<string, unknown>;
    expect(body.expectedVersion).toBe(1);
    expect(body.basics).toEqual({ firstName: 'Ana', cityId: '28079', gender: 'woman' });
    expect(JSON.stringify(body)).not.toContain('1995');
    expect(body).not.toHaveProperty('photos');
    expect((body.about as { bio: string }).bio).toBe('Hola');
    expect(saved.basics.cityId).toBe('28079');
    expect(saved.eligibility).toBeDefined();
  });

  it('updatePreferences is a PUT with the version', async () => {
    const { api, repo } = make();
    await repo.saveProfile(input);
    await repo.updatePreferences(
      { genders: ['man'], anyGender: false, ageMin: 25, ageMax: 40, maxDistanceKm: 50 },
      { expectedVersion: 3 },
    );
    const call = api.calls.find((c) => c.method === 'PUT' && c.path === '/me/preferences');
    expect(call?.body).toEqual({
      expectedVersion: 3,
      genders: ['man'],
      anyGender: false,
      ageMin: 25,
      ageMax: 40,
      maxDistanceKm: 50,
    });
  });

  it('roles use PUT /me/roles and the server answer', async () => {
    const { api, repo } = make();
    expect(await repo.roles?.get()).toEqual({ cupid: true, seeking: false });
    expect(await repo.roles?.set({ cupid: false, seeking: true })).toEqual({
      cupid: false,
      seeking: true,
    });
    expect(api.calls.some((c) => c.method === 'PUT' && c.path === '/me/roles')).toBe(true);
  });

  it('getCatalog is local (no request) and there are no sample photos', async () => {
    const { api, repo } = make();
    expect((await repo.getCatalog()).genders.length).toBeGreaterThan(0);
    expect(repo).not.toHaveProperty('listSamplePhotos');
    expect(api.calls).toHaveLength(0);
  });
});

describe('api repository: draft', () => {
  it('saves values without photos or birth date and reads server photos back', async () => {
    const { api, repo } = make({ photos: [photoMeta('p1', 0)] });
    await repo.saveDraft({
      step: 'about',
      updatedAt: 'x',
      values: {
        firstName: 'Ana',
        birthDate: { day: '15', month: '6', year: '1995' },
        city: 'Madrid',
        cityId: '28079',
        gender: 'woman',
        photos: [{ id: 'local' } as never],
        bio: 'Hola',
        occupation: '',
        interests: [],
        preferences: null,
      },
    });
    const body = api.calls.find((c) => c.method === 'PUT')?.body as {
      step: string;
      values: Record<string, unknown>;
    };
    expect(body.step).toBe('about');
    expect(body.values).not.toHaveProperty('photos');
    expect(body.values).not.toHaveProperty('birthDate');
    expect(body.values.cityId).toBe('28079');
    const draft = await repo.getDraft();
    expect(draft?.step).toBe('about');
    expect(draft?.values.cityId).toBe('28079');
    expect(draft?.values.photos.map((p) => p.id)).toEqual(['p1']);
    await repo.discardDraft();
    expect(await repo.getDraft()).toBeNull();
  });
});

describe('api repository: borradores antiguos', () => {
  it('loads a draft with removed fields, old interest ids and the removed «prompts» step', async () => {
    const { repo } = make({
      draft: {
        step: 'prompts',
        updatedAt: 'x',
        values: {
          firstName: 'Ana',
          interests: ['running', 'cycling', 'books', 'dogs', 'nope', 'music'],
          lifestyle: ['early_bird'],
          traits: ['curious'],
          prompts: [{ questionId: 'sunday', answer: 'Paseo' }],
        },
      } as never,
    });
    const draft = await repo.getDraft();
    expect(draft?.step).toBe('preview');
    expect(draft?.values.interests).toEqual(['sport', 'reading', 'music']);
    expect(draft?.values).not.toHaveProperty('lifestyle');
    expect(draft?.values).not.toHaveProperty('prompts');
  });
});

describe('api repository: localities', () => {
  it('does not call the API below 2 characters', async () => {
    const { api, repo } = make();
    expect(await repo.searchLocalities(' M ')).toEqual([]);
    expect(api.calls).toHaveLength(0);
    expect((await repo.searchLocalities('Ma')).map((l) => l.id)).toEqual(['28079']);
    expect(api.calls[0]?.path).toBe('/catalog/localities?q=Ma&limit=20');
  });
});

describe('api repository: errors', () => {
  it('422 becomes ProfileValidationError with the field errors', async () => {
    const { api, repo } = make();
    api.failNext(
      'PATCH',
      apiError(422, 'validation_failed', {
        errors: [{ field: 'basics.firstName', code: 'required' }],
      }),
    );
    const error = await repo.saveProfile(input).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ProfileValidationError);
    expect((error as ProfileValidationError).errors).toEqual([
      { field: 'basics.firstName', code: 'required' },
    ]);
  });

  it('409 version_conflict is typed and carries the current version', async () => {
    const { repo } = make();
    const error = await repo.saveProfile(input, { expectedVersion: 99 }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(VersionConflictError);
    expect((error as VersionConflictError).currentVersion).toBe(1);
  });

  it('403 consent_required is typed', async () => {
    const { api, repo } = make();
    api.failNext('PUT /me/roles', apiError(403, 'consent_required'));
    await expect(repo.roles?.set({ cupid: true, seeking: true })).rejects.toBeInstanceOf(
      ConsentRequiredError,
    );
  });

  it.each(['network', 'timeout', 'unavailable'] as const)(
    '%s becomes ConnectionError (never the mock)',
    async (kind) => {
      const { api, repo } = make();
      api.failNext('GET /me/profile', new AuthError({ kind }));
      const error = await repo.getMyProfile().catch((e: unknown) => e);
      expect(error).toBeInstanceOf(ConnectionError);
      expect((error as ConnectionError).kind).toBe(kind);
    },
  );

  it('a late response after dispose is never delivered', async () => {
    const { api, repo } = make({ profile: emptyProfile({ profileStatus: 'incomplete' }) });
    const gate = api.hold('GET /me/profile');
    const pending = repo.getMyProfile();
    repo.dispose();
    gate.release();
    await expect(pending).rejects.toBeInstanceOf(ScopeDisposedError);
    await expect(repo.getMyProfile()).rejects.toBeInstanceOf(ScopeDisposedError);
  });
});

describe('api repository: photos', () => {
  it('reserves, uploads the binary with progress and returns the confirmed photo', async () => {
    const { api, repo } = make();
    const progress: number[] = [];
    const phases: string[] = [];
    const photo = await repo.uploadPhoto(upload(), {
      onProgress: (f) => progress.push(f),
      onPhase: (p) => phases.push(p),
    });
    const reserve = api.calls.find((c) => c.method === 'POST');
    expect(reserve?.path).toBe('/me/photos/uploads');
    // Sin byteSize del selector se mide el fichero (D-5): lo definitivo lo valida el servidor.
    expect(reserve?.body).toMatchObject({
      clientUploadId: '11111111-1111-4111-8111-111111111111',
      mimeType: 'image/jpeg',
      byteSize: 4321,
      crop: { x: 0, y: 0, width: 0.8, height: 1 },
      replacesPhotoId: null,
    });
    expect(api.uploads[0]).toMatchObject({ mimeType: 'image/jpeg', size: 4321 });
    expect(api.uploads[0]?.path).toBe(
      '/api/v1/me/photos/photo-for-11111111-1111-4111-8111-111111111111/content',
    );
    expect(progress).toEqual([0.5, 1]);
    expect(phases).toEqual(['reserving', 'uploading', 'processing']);
    expect(photo.processingStatus).toBe('ready');
    expect(photo.ref.kind === 'remote' && photo.ref.url.startsWith(BASE)).toBe(true);
  });

  it('is idempotent by clientUploadId: repeating returns the same photo without uploading again', async () => {
    const { api, repo } = make();
    const first = await repo.uploadPhoto(upload());
    const again = await repo.uploadPhoto(upload());
    expect(again.id).toBe(first.id);
    expect(api.photos).toHaveLength(1);
    expect(api.uploads).toHaveLength(1);
  });

  it('a failed upload keeps the previous photo when replacing; retry with the same id works', async () => {
    const { api, repo } = make({ photos: [photoMeta('old', 0)] });
    api.failNext('PUT /api/v1/me/photos/', new AuthError({ kind: 'network' }));
    const replacing = upload({ replacesPhotoId: 'old' });
    await expect(repo.uploadPhoto(replacing)).rejects.toBeInstanceOf(ConnectionError);
    expect(api.photos.map((p) => p.id)).toEqual(['old']);
    const done = await repo.uploadPhoto(replacing);
    expect(api.photos.map((p) => p.id)).toEqual([done.id]);
    expect(api.calls.filter((c) => c.method === 'POST')).toHaveLength(2);
    expect(
      (api.calls.find((c) => c.method === 'POST')?.body as { clientUploadId: string })
        .clientUploadId,
    ).toBe(replacing.clientUploadId);
  });

  it('cancelling discards the pending reservation and reports cancelled', async () => {
    const { api, repo } = make();
    api.uploadHangs = true;
    const controller = new AbortController();
    const pending = repo.uploadPhoto(upload({ byteSize: 1000 }), { signal: controller.signal });
    await new Promise((r) => setTimeout(r, 0));
    controller.abort();
    const error = await pending.catch((e: unknown) => e);
    expect(error).toBeInstanceOf(PhotoOperationError);
    expect((error as PhotoOperationError).code).toBe('cancelled');
    expect(
      api.calls.some((c) => c.method === 'DELETE' && c.path.startsWith('/me/photos/photo-for-')),
    ).toBe(true);
  });

  it.each([
    [413, 'file_too_large', 'file_too_large'],
    [415, 'unsupported_media_type', 'unsupported_media_type'],
    [409, 'photo_limit_reached', 'photo_limit_reached'],
    [429, 'rate_limited', 'rate_limited'],
  ])('%s maps to PhotoOperationError(%s)', async (status, code, expected) => {
    const { api, repo } = make();
    api.failNext('POST /me/photos/uploads', apiError(status, code));
    const error = await repo.uploadPhoto(upload({ byteSize: 10 })).catch((e: unknown) => e);
    expect((error as PhotoOperationError).code).toBe(expected);
  });

  it('422 invalid_image on the binary is reported with its code', async () => {
    const { api, repo } = make();
    api.failNext(
      'PUT /api/v1/me/photos/',
      apiError(422, 'validation_failed', { errors: [{ field: 'photo', code: 'invalid_image' }] }),
    );
    const error = await repo.uploadPhoto(upload({ byteSize: 10 })).catch((e: unknown) => e);
    expect((error as PhotoOperationError).code).toBe('invalid_image');
  });

  it('crop, reorder and delete go through the server and return its answer', async () => {
    const { api, repo } = make({ photos: [photoMeta('a', 0), photoMeta('b', 1)] });
    const cropped = await repo.updatePhotoCrop('b', { x: 0.1, y: 0, width: 0.8, height: 1 });
    expect(cropped.crop).toEqual({ x: 0.1, y: 0, width: 0.8, height: 1 });
    const reordered = await repo.reorderPhotos(['b', 'a']);
    expect(reordered.map((p) => p.id)).toEqual(['b', 'a']);
    expect(api.calls.find((c) => c.path === '/me/photos/order')?.body).toEqual({
      photoIds: ['b', 'a'],
    });
    await repo.deletePhoto('a');
    expect((await repo.listPhotos()).map((p) => p.id)).toEqual(['b']);
  });
});
