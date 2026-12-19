import { AuthError } from '@/domain/auth/types';
import { ConnectionsError } from '@/domain/connections';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { BASE, apiError, createFakeApi } from '@/test/fakeApi';
import { fakeRec, installFakeConnections } from '@/test/fakeConnections';

import { createApiConnectionsRepository } from './apiConnectionsRepository';

function make() {
  const api = createFakeApi();
  const server = installFakeConnections(api, {
    recs: [
      fakeRec('r1', 'Lucía'),
      fakeRec('r2', 'Marta', { state: 'interested', undoable: true }),
      fakeRec('r3', 'Irene', { state: 'declined' }),
    ],
  });
  return { api, server, repo: createApiConnectionsRepository(api.transport) };
}
const paths = (api: ReturnType<typeof createFakeApi>) =>
  api.calls.map((c) => `${c.method} ${c.path}`);

describe('api connections repository: feed mapping', () => {
  it('maps real recommendations to the domain: community origin, absolute signed photos, no distance or numbers', async () => {
    const { repo, api } = make();
    const feed = await repo.getFeed();
    expect(paths(api)).toEqual(['GET /recommendations']);
    expect(feed).toMatchObject({ eligibility: 'ready', hasMore: false, pendingCelebrations: 0 });
    expect(feed.items.map((r) => [r.id, r.status])).toEqual([
      ['r1', 'pending'],
      ['r2', 'accepted'],
      ['r3', 'dismissed'],
    ]);
    const first = feed.items[0]!;
    expect(first).toMatchObject({
      origin: 'community',
      communitySupport: { supporters: 0, evaluations: 0, isSimulated: false },
      sharedInterests: ['Senderismo'],
      affinityReasons: ['Senderismo'],
    });
    expect(first.profile).toMatchObject({
      id: 'r1',
      displayName: 'Lucía',
      age: 31,
      city: 'Madrid',
      isSynthetic: false,
      interests: ['Senderismo'],
    });
    expect(first.profile.distanceKm).toBeUndefined();
    expect(first.profile.photos[0]?.source).toEqual({
      uri: `${BASE}/api/v1/media/connections/recommendations/r1/other/0/full?exp=1&sig=a`,
    });
    expect(first.controls).toEqual({ canUndo: false, canWithdraw: false, canRecover: false });
    expect(feed.items[1]!.controls).toEqual({
      canUndo: true,
      canWithdraw: true,
      canRecover: false,
    });
  });

  it('carries the server eligibility and an empty list untouched', async () => {
    const { repo, server } = make();
    server.eligibility = 'consent_required';
    const feed = await repo.getFeed(5);
    expect(feed.eligibility).toBe('consent_required');
    expect(feed.items).toEqual([]);
  });
});

describe('api connections repository: decisions', () => {
  it('sends the decision with its operationId and returns the server receipt', async () => {
    const { repo, api } = make();
    const receipt = await repo.decide('r1', 'interested', 'op-1');
    expect(api.calls.at(-1)).toMatchObject({
      method: 'POST',
      path: '/recommendations/r1/decision',
      body: { decision: 'interested', operationId: 'op-1' },
    });
    expect(receipt).toMatchObject({
      kind: 'decide',
      state: 'interested',
      matchId: null,
      replayed: false,
      operationId: 'op-1',
    });
  });

  it('a repeated operationId returns the original result (replayed)', async () => {
    const { repo, server } = make();
    await repo.decide('r1', 'declined', 'op-1');
    const again = await repo.decide('r1', 'declined', 'op-1');
    expect(again.replayed).toBe(true);
    expect(server.recs[0]!.state).toBe('declined');
  });

  it('only carries a matchId when the server created the match', async () => {
    const { repo, server } = make();
    server.recs[0]!.otherInterested = true;
    const none = await repo.decide('r3', 'declined', 'op-0');
    expect(none.matchId).toBeNull();
    const matched = await repo.decide('r1', 'interested', 'op-2');
    expect(matched.matchId).toBe('m-r1');
    expect(matched.matchStatus).toBe('active');
  });

  it.each(['undo', 'withdraw', 'recover'] as const)('%s posts to its own route', async (kind) => {
    const { repo, api, server } = make();
    // Estado en el que cada reversión es válida.
    server.recs[1]!.undoable = kind === 'undo';
    server.recs[2]!.undoable = false;
    const id = kind === 'recover' ? 'r3' : 'r2';
    await repo.revert(id, kind, 'op-r');
    expect(api.calls.at(-1)).toMatchObject({
      method: 'POST',
      path: `/recommendations/${id}/${kind}`,
      body: { operationId: 'op-r' },
    });
  });

  it('looks up an earlier operation', async () => {
    const { repo } = make();
    await repo.decide('r1', 'declined', 'op-1');
    expect((await repo.getOperation('op-1')).state).toBe('declined');
    await expect(repo.getOperation('nope')).rejects.toMatchObject({ code: 'operation_not_found' });
  });
});

describe('api connections repository: errors', () => {
  it('translates codes to typed errors, with the match of already_matched', async () => {
    const { repo, server } = make();
    await repo.decide('r1', 'interested', 'op-1');
    await expect(repo.decide('r1', 'declined', 'op-2')).rejects.toMatchObject({
      code: 'decision_conflict',
    });
    server.matches.push({ id: 'm-r2', name: 'Marta', status: 'active', celebrate: false });
    const error = await repo.revert('r2', 'withdraw', 'op-3').catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ConnectionsError);
    expect(error).toMatchObject({ code: 'already_matched', matchId: 'm-r2' });
  });

  it('maps 410 to expired / unavailable and unknown recommendations to not found', async () => {
    const { repo, server } = make();
    server.recs[0]!.gone = 'recommendation_expired';
    await expect(repo.decide('r1', 'declined', 'a')).rejects.toMatchObject({
      code: 'recommendation_expired',
    });
    await expect(repo.decide('zzz', 'declined', 'b')).rejects.toMatchObject({
      code: 'recommendation_not_found',
    });
  });

  it('turns network failures and 5xx into a recoverable ConnectionError', async () => {
    const { repo, api } = make();
    api.failNext('POST /recommendations/r1/decision', apiError(500, 'unknown'));
    await expect(repo.decide('r1', 'declined', 'a')).rejects.toBeInstanceOf(ConnectionError);
    api.failNext('GET /recommendations', new AuthError({ kind: 'network' }));
    await expect(repo.getFeed()).rejects.toBeInstanceOf(ConnectionError);
  });

  it('maps a 429 without code to rate_limited', async () => {
    const { repo, api } = make();
    api.failNext(
      'POST /recommendations/r1/decision',
      apiError(429, 'unknown', { retryAfterSeconds: 3 }),
    );
    await expect(repo.decide('r1', 'declined', 'a')).rejects.toMatchObject({
      code: 'rate_limited',
      retryAfterSeconds: 3,
    });
  });
});

describe('api connections repository: connections, celebration and impact', () => {
  it('lists active connections with only name, age, city and main photo', async () => {
    const { repo, server } = make();
    server.matches.push({ id: 'm1', name: 'Lucía', status: 'active', celebrate: true });
    const page = await repo.listConnections();
    expect(page.nextCursor).toBeNull();
    const c = page.items[0]!;
    expect(c).toMatchObject({ id: 'm1', status: 'active', celebrate: true });
    expect(c.profile).toMatchObject({ displayName: 'Lucía', age: 31, city: 'Madrid', bio: '' });
    expect(c.profile.photos).toHaveLength(1);
    expect(c.profile.interests).toEqual([]);
  });

  it('maps a detail with sparks, and a null person when unavailable; chat is not available', async () => {
    const { repo, server } = make();
    server.matches.push(
      { id: 'm1', name: 'Lucía', status: 'active', celebrate: false },
      { id: 'm2', name: 'Marta', status: 'unavailable', celebrate: false },
    );
    const d = await repo.getConnection('m1');
    expect(d.profile?.displayName).toBe('Lucía');
    expect(d.sparks).toEqual([{ kind: 'interest', label: 'Senderismo' }]);
    expect(d.chatAvailable).toBe(false);
    expect((await repo.getConnection('m2')).profile).toBeNull();
    await expect(repo.getConnection('zz')).rejects.toMatchObject({ code: 'match_not_found' });
  });

  it('marks celebrated and ends a connection with an operationId', async () => {
    const { repo, api, server } = make();
    server.matches.push({ id: 'm1', name: 'Lucía', status: 'active', celebrate: true });
    await repo.markCelebrated('m1');
    expect(server.celebratedCalls).toEqual(['m1']);
    const end = await repo.endConnection('m1', 'op-end');
    expect(end).toMatchObject({ kind: 'end_match', matchStatus: 'ended' });
    expect(api.calls.at(-1)).toMatchObject({
      path: '/matches/m1/end',
      body: { operationId: 'op-end' },
    });
  });

  it('reads the impact as plain aggregates', async () => {
    const { repo, server } = make();
    server.impact = { connections: 3, supportedPairs: 4, recommendations: 6 };
    expect(await repo.getImpact()).toEqual({
      evaluated: 12,
      fits: 5,
      supportedPairs: 4,
      recommendations: 6,
      connections: 3,
    });
  });
});

describe('api connections repository: dispose', () => {
  it('sends nothing and resolves nothing after dispose', async () => {
    const { repo, api } = make();
    const before = api.calls.length;
    repo.dispose();
    await expect(repo.getFeed()).rejects.toBeInstanceOf(ScopeDisposedError);
    await expect(repo.decide('r1', 'declined', 'x')).rejects.toBeInstanceOf(ScopeDisposedError);
    expect(api.calls).toHaveLength(before);
  });

  it('drops a response that arrives after dispose', async () => {
    const { repo, api } = make();
    const gate = api.hold('GET /recommendations');
    const pending = repo.getFeed();
    repo.dispose();
    gate.release();
    await expect(pending).rejects.toBeInstanceOf(ScopeDisposedError);
  });
});
