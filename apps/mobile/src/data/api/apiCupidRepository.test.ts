import { AssignmentError } from '@/domain/assignments';
import { AuthError } from '@/domain/auth/types';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { BASE, apiError, assignment, createFakeApi, pairMember } from '@/test/fakeApi';

import { createApiCupidRepository } from './apiCupidRepository';

function make(ids: string[] = ['a1', 'a2', 'a3']) {
  const api = createFakeApi();
  api.cupid.pool = ids.map((id) => assignment(id));
  return { api, repo: createApiCupidRepository(api.transport) };
}

describe('api cupid repository: mapping', () => {
  it('lists, requests and maps a pair to the domain with opaque ids and absolute photo URLs', async () => {
    const { api, repo } = make();
    expect((await repo.listAssignments()).items).toEqual([]);
    const batch = await repo.requestAssignments(2);
    expect(api.calls.map((c) => `${c.method} ${c.path}`)).toEqual([
      'GET /cupid/assignments',
      'POST /cupid/assignments',
    ]);
    expect(api.calls[1]?.body).toEqual({ want: 2 });
    expect(batch).toMatchObject({ maxOpen: 3, exhausted: false, previewNavigation: true });
    const pair = batch.items[0]!;
    expect(pair).toMatchObject({ id: 'a1', assignmentId: 'a1', viewed: false });
    expect(pair.first.id).toBe('a1:first');
    expect(pair.second.id).toBe('a1:second');
    expect(pair.first).toMatchObject({
      displayName: 'Ana',
      age: 30,
      city: 'Madrid',
      occupation: 'Diseñadora',
      isSynthetic: false,
      interests: ['Senderismo'],
    });
    expect(pair.first.photos[0]?.source).toEqual({
      uri: `${BASE}/api/v1/media/assignments/a1/first/0/full?exp=1&sig=a`,
    });
    expect(pair.first.portraits.length).toBeGreaterThanOrEqual(1);
    // Chispas del servidor; sin distancia (la API nunca la expone).
    expect(pair.sparks).toEqual([{ kind: 'interest', label: 'Senderismo' }]);
    expect(pair.distanceBetweenKm).toBeUndefined();
  });

  it('maps catalogue labels, prompt questions, traits and the photo crop', async () => {
    const { api, repo } = make([]);
    const crop = { x: 0.1, y: 0, width: 0.8, height: 1 };
    const a = assignment('b1');
    a.first = pairMember(
      'first',
      'Ana',
      {
        traits: ['curious'] as never,
        prompts: [{ questionId: 'sunday', answer: 'Paseo' }],
        city: null,
        occupation: null,
      },
      2,
      'b1',
    );
    a.first.photos[0]!.crop = crop;
    api.cupid.pool = [a];
    const first = (await repo.requestAssignments(1)).items[0]!.first;
    expect(first.photos).toHaveLength(2);
    expect(first.photos[0]?.crop).toEqual(crop);
    expect(first.prompts[0]).toMatchObject({ answer: 'Paseo' });
    expect(first.prompts[0]?.question).not.toBe('sunday');
    expect(first.traits).toHaveLength(1);
    expect(first.city).toBe('');
    expect(first.occupation).toBeUndefined();
  });

  it('the domain contains no field the API does not provide (privacy allow-list)', async () => {
    const { api, repo } = make();
    // Un servidor con campos de más nunca los filtra hacia el dominio.
    const spy = api.transport.request;
    api.transport.request = (async (spec: never) => {
      const out = (await spy(spec)) as { items?: Record<string, unknown>[] };
      for (const item of out.items ?? []) {
        item.accountId = 'secret-account';
        item.score = 999;
        (item.first as Record<string, unknown>).email = 'a@example.com';
        (item.first as Record<string, unknown>).birthDate = '1990-01-01';
        (item.first as Record<string, unknown>).gender = 'woman';
        (item.first as Record<string, unknown>).distanceKm = 3;
      }
      return out;
    }) as typeof spy;
    const pair = (await repo.requestAssignments(1)).items[0]!;
    const json = JSON.stringify(pair);
    for (const leak of [
      'secret-account',
      '999',
      'a@example.com',
      '1990-01-01',
      'woman',
      'distance',
    ]) {
      expect(json).not.toContain(leak);
    }
    expect(Object.keys(pair).sort()).toEqual(
      [
        'affinityHints',
        'assignmentId',
        'expiresAt',
        'first',
        'id',
        'mediaExpiresAt',
        'second',
        'sharedInterests',
        'sparks',
        'viewed',
      ].sort(),
    );
    expect(Object.keys(pair.first).sort()).toEqual(
      [
        'age',
        'avatarSeed',
        'bio',
        'city',
        'displayName',
        'goals',
        'id',
        'interests',
        'isSynthetic',
        'lifestyle',
        'occupation',
        'photos',
        'portraits',
        'prompts',
        'tagline',
        'traits',
      ].sort(),
    );
  });

  it('getAssignment, confirmView and previewSkip use the documented routes', async () => {
    const { api, repo } = make();
    await repo.requestAssignments(2);
    api.calls.length = 0;
    expect((await repo.getAssignment('a1')).viewed).toBe(false);
    expect((await repo.confirmView('a1')).viewed).toBe(true);
    await expect(repo.previewSkip('a1')).resolves.toBeUndefined();
    expect(api.calls.map((c) => `${c.method} ${c.path}`)).toEqual([
      'GET /cupid/assignments/a1',
      'POST /cupid/assignments/a1/view',
      'POST /cupid/assignments/a1/preview-skip',
    ]);
  });
});

describe('api cupid repository: errors', () => {
  it.each([
    [403, 'cupid_role_required'],
    [404, 'assignment_not_found'],
    [410, 'assignment_expired'],
    [410, 'assignment_unavailable'],
  ] as const)('types %i %s by code', async (status, code) => {
    const { api, repo } = make();
    api.failNext('GET /cupid/assignments', apiError(status, code));
    await expect(repo.listAssignments()).rejects.toMatchObject({ code });
  });

  it('keeps retryAfterSeconds on 429 and never the server detail', async () => {
    const { api, repo } = make();
    api.failNext(
      'POST /cupid/assignments',
      apiError(429, 'rate_limited', { retryAfterSeconds: 7 }),
    );
    const err = await repo.requestAssignments(2).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(AssignmentError);
    expect(err).toMatchObject({ code: 'rate_limited', retryAfterSeconds: 7 });
  });

  it.each(['network', 'timeout', 'unavailable'] as const)(
    'maps %s to ConnectionError',
    async (kind) => {
      const { api, repo } = make();
      api.failNext('GET /cupid', new AuthError({ kind }));
      await expect(repo.listAssignments()).rejects.toBeInstanceOf(ConnectionError);
    },
  );

  it('never falls back to anything else on unknown API errors', async () => {
    const { api, repo } = make();
    api.failNext('GET /cupid', apiError(500, 'unknown'));
    await expect(repo.listAssignments()).rejects.toBeInstanceOf(AuthError);
  });
});

describe('api cupid repository: dispose', () => {
  it('nothing leaves or resolves after dispose', async () => {
    const { api, repo } = make();
    const gate = api.hold('GET /cupid/assignments');
    const pending = repo.listAssignments();
    repo.dispose();
    gate.release();
    await expect(pending).rejects.toBeInstanceOf(ScopeDisposedError);
    const before = api.calls.length;
    for (const call of [
      () => repo.listAssignments(),
      () => repo.requestAssignments(2),
      () => repo.getAssignment('a1'),
      () => repo.confirmView('a1'),
      () => repo.previewSkip('a1'),
    ]) {
      await expect(call()).rejects.toBeInstanceOf(ScopeDisposedError);
    }
    expect(api.calls.length).toBe(before);
  });
});
