import { AuthError } from '@/domain/auth/types';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { ReputationError } from '@/domain/reputation';
import { installFakeReputation } from '@/features/reputation/testKit';
import { apiError, createFakeApi } from '@/test/fakeApi';

import { createApiReputationRepository } from './apiReputationRepository';

function make() {
  const api = createFakeApi();
  installFakeReputation(api);
  return { api, repo: createApiReputationRepository(api.transport) };
}

describe('api reputation repository', () => {
  it('uses the contract routes, methods and bodies', async () => {
    const { api, repo } = make();
    await repo.getReputation();
    await repo.getHistory();
    await repo.setRankingParticipation(true);
    await repo.getBadges();
    await repo.getRanking(null);
    await repo.getRanking('a b=');
    await repo.getFeedback('m 1');
    await repo.sendFeedback('m1', 'negative');
    await expect(repo.getCupid('x/y')).rejects.toEqual(new ReputationError('cupid_not_found'));
    expect(api.calls.map((c) => `${c.method} ${c.path}`)).toEqual([
      'GET /cupid/reputation',
      'GET /cupid/reputation/history',
      'PUT /cupid/reputation/ranking-participation',
      'GET /cupid/badges',
      'GET /cupid/ranking',
      'GET /cupid/ranking?cursor=a%20b%3D',
      'GET /matches/m%201/recommendation-feedback',
      'PUT /matches/m1/recommendation-feedback',
      'GET /cupid/ranking/x%2Fy',
    ]);
    expect(api.calls[2]!.body).toEqual({ participate: true });
    expect(api.calls[7]!.body).toEqual({ value: 'negative' });
  });

  it.each([
    [apiError(403, 'cupid_role_required'), new ReputationError('cupid_role_required')],
    [apiError(410, 'match_unavailable'), new ReputationError('match_unavailable')],
    [apiError(422, 'invalid_cursor'), new ReputationError('invalid_cursor')],
    [apiError(429, 'x'), new ReputationError('rate_limited')],
    [apiError(500, 'x'), new ConnectionError('unavailable')],
    [new AuthError({ kind: 'network' }), new ConnectionError('network')],
  ])('translates %#', async (failure, expected) => {
    const { api, repo } = make();
    api.failNext('GET /cupid/reputation', failure);
    await expect(repo.getReputation()).rejects.toEqual(expected);
  });

  it('keeps suspension errors as they are', async () => {
    const { api, repo } = make();
    const suspended = apiError(403, 'account_suspended');
    api.failNext('GET /cupid/badges', suspended);
    await expect(repo.getBadges()).rejects.toBe(suspended);
  });

  it('sends nothing after dispose and drops in-flight answers', async () => {
    const { api, repo } = make();
    const hold = api.hold('GET /cupid/badges');
    const pending = repo.getBadges();
    repo.dispose();
    hold.release();
    await expect(pending).rejects.toBeInstanceOf(ScopeDisposedError);
    const sent = api.calls.length;
    await expect(repo.getReputation()).rejects.toBeInstanceOf(ScopeDisposedError);
    expect(api.calls).toHaveLength(sent);
  });
});
