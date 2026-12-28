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
    expect(batch).toMatchObject({ maxOpen: 3, exhausted: false });
    expect(batch).not.toHaveProperty('previewNavigation');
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
      interests: ['Naturaleza'],
    });
    expect(pair.first.photos[0]?.source).toEqual({
      uri: `${BASE}/api/v1/media/assignments/a1/first/0/full?exp=1&sig=a`,
    });
    expect(pair.first.portraits.length).toBeGreaterThanOrEqual(1);
    // Sin distancia (la API nunca la expone) ni chispas: la frase llega incluida.
    expect(pair.quip).toEqual({
      text: 'Ocurrencia de ejemplo a1',
      source: 'generated',
      retryAfterSeconds: null,
    });
    expect(pair.distanceBetweenKm).toBeUndefined();
  });

  it('maps a null quip, the photo crop and missing city or occupation', async () => {
    const { api, repo } = make([]);
    const crop = { x: 0.1, y: 0, width: 0.8, height: 1 };
    const a = assignment('b1', ['Ana', 'Beto'], { quip: null });
    a.first = pairMember('first', 'Ana', { city: null, occupation: null }, 2, 'b1');
    a.first.photos[0]!.crop = crop;
    api.cupid.pool = [a];
    const pair = (await repo.requestAssignments(1)).items[0]!;
    expect(pair.quip).toBeNull();
    expect(pair.first.photos).toHaveLength(2);
    expect(pair.first.photos[0]?.crop).toEqual(crop);
    expect(pair.first.city).toBe('');
    expect(pair.first.occupation).toBeUndefined();
  });

  it('getQuip uses the assignment quip route and keeps only the documented fields', async () => {
    const { api, repo } = make();
    await repo.requestAssignments(1);
    api.cupid.quips.a1 = {
      text: 'Una frase',
      source: 'fallback',
      retryAfterSeconds: 4,
      model: 'secreto',
    } as never;
    await expect(repo.getQuip('a1')).resolves.toEqual({
      text: 'Una frase',
      source: 'fallback',
      retryAfterSeconds: 4,
    });
    expect(api.calls.at(-1)).toMatchObject({ method: 'GET', path: '/cupid/assignments/a1/quip' });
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
        'assignmentId',
        'expiresAt',
        'first',
        'id',
        'mediaExpiresAt',
        'quip',
        'second',
        'sharedInterests',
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
        'id',
        'interests',
        'isSynthetic',
        'occupation',
        'photos',
        'portraits',
        'tagline',
      ].sort(),
    );
  });

  it('getAssignment and confirmView use the documented routes (no preview-skip any more)', async () => {
    const { api, repo } = make();
    await repo.requestAssignments(2);
    api.calls.length = 0;
    expect((await repo.getAssignment('a1')).viewed).toBe(false);
    expect((await repo.confirmView('a1')).viewed).toBe(true);
    expect(api.calls.map((c) => `${c.method} ${c.path}`)).toEqual([
      'GET /cupid/assignments/a1',
      'POST /cupid/assignments/a1/view',
    ]);
    expect(repo).not.toHaveProperty('previewSkip');
  });
});

describe('api cupid repository: evaluations (Phase 6)', () => {
  const OP = '11111111-1111-4111-8111-111111111111';

  it('evaluate posts {decision, operationId} and maps the receipt with server counters', async () => {
    const { api, repo } = make();
    await repo.requestAssignments(2);
    api.calls.length = 0;
    const receipt = await repo.evaluate('a1', 'fit', OP);
    expect(api.calls).toEqual([
      {
        method: 'POST',
        path: '/cupid/assignments/a1/evaluation',
        body: { decision: 'fit', operationId: OP },
      },
    ]);
    expect(receipt).toMatchObject({
      assignmentId: 'a1',
      decision: 'fit',
      operationId: OP,
      replayed: false,
      activity: { evaluated: 1, fits: 1, noFits: 0 },
    });
  });

  it('a repeated operationId is a replay of the original (no second vote)', async () => {
    const { api, repo } = make();
    await repo.requestAssignments(2);
    await repo.evaluate('a1', 'no_fit', OP);
    const again = await repo.evaluate('a1', 'no_fit', OP);
    expect(again.replayed).toBe(true);
    expect(again.activity.evaluated).toBe(1);
    expect(api.cupid.evaluations).toHaveLength(1);
    expect((await repo.getOperation(OP)).replayed).toBe(true);
    expect(api.calls.at(-1)?.path).toBe(`/cupid/evaluations/operations/${OP}`);
  });

  it('getActivity and listHistory use the documented routes and expose no pair data', async () => {
    const { api, repo } = make();
    await repo.requestAssignments(2);
    await repo.evaluate('a1', 'fit', OP);
    api.calls.length = 0;
    const activity = await repo.getActivity();
    expect(activity.totals).toEqual({ evaluated: 1, fits: 1, noFits: 0 });
    expect(activity.recentDays).toHaveLength(1);
    const page = await repo.listHistory();
    const next = await repo.listHistory('c 1');
    expect(api.calls.map((c) => c.path)).toEqual([
      '/cupid/activity',
      '/cupid/evaluations',
      '/cupid/evaluations?cursor=c+1',
    ]);
    expect(page.items).toEqual([{ id: 'h0', decision: 'fit', evaluatedAt: expect.any(String) }]);
    expect(next.nextCursor).toBeNull();
    expect(JSON.stringify(page)).not.toMatch(/Ana|photo|first|second/);
  });

  it.each([
    [409, 'evaluation_conflict', 'evaluation_conflict'],
    [409, 'operation_id_reused', 'operation_id_reused'],
    [410, 'assignment_expired', 'assignment_expired'],
    [410, 'assignment_unavailable', 'assignment_unavailable'],
    [410, 'unknown', 'assignment_unavailable'],
    [404, 'assignment_not_found', 'assignment_not_found'],
    [403, 'cupid_role_required', 'cupid_role_required'],
    [429, 'daily_limit_reached', 'daily_limit_reached'],
  ] as const)('evaluate types %i %s as %s', async (status, code, expected) => {
    const { api, repo } = make();
    api.failNext('POST /cupid/assignments/a1/evaluation', apiError(status, code));
    await expect(repo.evaluate('a1', 'fit', OP)).rejects.toMatchObject({ code: expected });
  });

  it('keeps retryAfterSeconds on 429 rate_limited', async () => {
    const { api, repo } = make();
    api.failNext(
      'POST /cupid/assignments/a1/evaluation',
      apiError(429, 'rate_limited', { retryAfterSeconds: 9 }),
    );
    await expect(repo.evaluate('a1', 'fit', OP)).rejects.toMatchObject({
      code: 'rate_limited',
      retryAfterSeconds: 9,
    });
  });

  it('5xx and network failures are recoverable (ConnectionError); 404 operation is typed', async () => {
    const { api, repo } = make();
    api.failNext('POST /cupid/assignments/a1/evaluation', apiError(503, 'unknown'));
    await expect(repo.evaluate('a1', 'fit', OP)).rejects.toBeInstanceOf(ConnectionError);
    api.failNext('POST /cupid/assignments/a1/evaluation', new AuthError({ kind: 'timeout' }));
    await expect(repo.evaluate('a1', 'fit', OP)).rejects.toBeInstanceOf(ConnectionError);
    await expect(repo.getOperation(OP)).rejects.toMatchObject({ code: 'operation_not_found' });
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
      () => repo.evaluate('a1', 'fit', '11111111-1111-4111-8111-111111111111'),
      () => repo.getOperation('11111111-1111-4111-8111-111111111111'),
      () => repo.getActivity(),
      () => repo.listHistory(),
    ]) {
      await expect(call()).rejects.toBeInstanceOf(ScopeDisposedError);
    }
    expect(api.calls.length).toBe(before);
  });
});
