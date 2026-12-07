import AsyncStorage from '@react-native-async-storage/async-storage';

import { parseEnv } from '@/config/env';

import { recommendations as fixtureRecs } from './fixtures';
import { createMockRepositories, RECOMMENDATIONS_STORAGE_KEY } from './mockRepositories';

beforeEach(async () => {
  await AsyncStorage.clear();
});

describe('mock repositories', () => {
  it('paginates pairs with a cursor until exhausted', async () => {
    const { cupid } = createMockRepositories({ latencyMs: 0, pageSize: 4 });
    const seen: string[] = [];
    let cursor: string | null = null;
    let pages = 0;
    do {
      const page = await cupid.getPairs(cursor);
      seen.push(...page.items.map((p) => p.id));
      cursor = page.nextCursor;
      pages++;
    } while (cursor);
    expect(seen.length).toBeGreaterThanOrEqual(10);
    expect(new Set(seen).size).toBe(seen.length);
    expect(pages).toBe(Math.ceil(seen.length / 4));
  });

  it('only exposes synthetic adult profiles', async () => {
    const { cupid } = createMockRepositories({ latencyMs: 0, pageSize: 100 });
    const page = await cupid.getPairs();
    for (const pair of page.items) {
      for (const p of [pair.first, pair.second]) {
        expect(p.isSynthetic).toBe(true);
        expect(p.age).toBeGreaterThanOrEqual(18);
        expect(p.age).toBeLessThanOrEqual(60);
      }
    }
  });

  it('accepts evaluations for known pairs and rejects unknown ones', async () => {
    const { cupid } = createMockRepositories({ latencyMs: 0 });
    const { items } = await cupid.getPairs();
    const id = items[0]!.id;
    await expect(cupid.submitEvaluation({ pairId: id, verdict: 'fit' })).resolves.toEqual({
      accepted: true,
    });
    await expect(cupid.submitEvaluation({ pairId: 'nope', verdict: 'fit' })).resolves.toEqual({
      accepted: false,
    });
  });

  it('rejects an invalid cursor', async () => {
    const { cupid } = createMockRepositories({ latencyMs: 0 });
    await expect(cupid.getPairs('abc')).rejects.toThrow(/cursor/);
  });

  it('lists >= 5 recommendations and records responses', async () => {
    const { recommendations } = createMockRepositories({ latencyMs: 0 });
    const list = await recommendations.list();
    expect(list.length).toBeGreaterThanOrEqual(5);
    expect(list.every((r) => r.status === 'pending' && r.communitySupport.isSimulated)).toBe(true);
    const updated = await recommendations.respond(list[0]!.id, 'accepted');
    expect(updated.status).toBe('accepted');
    expect((await recommendations.list())[0]!.status).toBe('accepted');
    await expect(recommendations.respond('missing', 'dismissed')).rejects.toThrow();
  });

  it('returns a synthetic user', async () => {
    const { profile } = createMockRepositories({ latencyMs: 0 });
    expect((await profile.getMe()).isSynthetic).toBe(true);
  });

  it('submitEvaluation is idempotent per pair and retractEvaluation is safe', async () => {
    const { cupid } = createMockRepositories({ latencyMs: 0 });
    const id = (await cupid.getPairs()).items[0]!.id;
    await cupid.submitEvaluation({ pairId: id, verdict: 'fit' });
    await expect(cupid.submitEvaluation({ pairId: id, verdict: 'no_fit' })).resolves.toEqual({
      accepted: true,
    });
    await expect(cupid.retractEvaluation(id)).resolves.toBeUndefined();
    await expect(cupid.retractEvaluation(id)).resolves.toBeUndefined();
    await expect(cupid.retractEvaluation('unknown')).resolves.toBeUndefined();
  });

  it('persists recommendation decisions across instances and resets them', async () => {
    const first = createMockRepositories({ latencyMs: 0 });
    const list = await first.recommendations.list();
    await first.recommendations.respond(list[1]!.id, 'dismissed');
    expect(await AsyncStorage.getItem(RECOMMENDATIONS_STORAGE_KEY)).toContain('dismissed');

    const second = createMockRepositories({ latencyMs: 0 });
    expect((await second.recommendations.list())[1]!.status).toBe('dismissed');

    await second.demo!.reset();
    expect(await AsyncStorage.getItem(RECOMMENDATIONS_STORAGE_KEY)).toBeNull();
    const third = createMockRepositories({ latencyMs: 0 });
    expect((await third.recommendations.list()).every((r) => r.status === 'pending')).toBe(true);
    expect((await second.recommendations.list()).every((r) => r.status === 'pending')).toBe(true);
  });

  it('does not touch storage when persistence is disabled', async () => {
    const repos = createMockRepositories({ latencyMs: 0, persist: false });
    const list = await repos.recommendations.list();
    await repos.recommendations.respond(list[0]!.id, 'accepted');
    expect(await AsyncStorage.getItem(RECOMMENDATIONS_STORAGE_KEY)).toBeNull();
  });

  it('tolerates corrupted persisted data', async () => {
    await AsyncStorage.setItem(RECOMMENDATIONS_STORAGE_KEY, '{not json');
    const repos = createMockRepositories({ latencyMs: 0 });
    expect((await repos.recommendations.list()).every((r) => r.status === 'pending')).toBe(true);
  });

  it('lists recommendations ordered by community support (stable, descending)', async () => {
    const { recommendations } = createMockRepositories({ latencyMs: 0, persist: false });
    const list = await recommendations.list();
    const supporters = list.map((r) => r.communitySupport.supporters);
    expect(supporters).toEqual([...supporters].sort((a, b) => b - a));
    expect(list.map((r) => r.id).sort()).toEqual(fixtureRecs.map((r) => r.id).sort());
    // El orden base de los fixtures no está ordenado: la lista sí lo está.
    expect(fixtureRecs.map((r) => r.communitySupport.supporters)).not.toEqual(supporters);
  });

  it('reverts a decision with respond(id, "pending") and removes it from storage', async () => {
    const repos = createMockRepositories({ latencyMs: 0 });
    const id = (await repos.recommendations.list())[0]!.id;
    await repos.recommendations.respond(id, 'dismissed');
    expect(await AsyncStorage.getItem(RECOMMENDATIONS_STORAGE_KEY)).toContain(id);

    const reverted = await repos.recommendations.respond(id, 'pending');
    expect(reverted.status).toBe('pending');
    expect(await AsyncStorage.getItem(RECOMMENDATIONS_STORAGE_KEY)).not.toContain(id);
    const fresh = createMockRepositories({ latencyMs: 0 });
    expect((await fresh.recommendations.list()).every((r) => r.status === 'pending')).toBe(true);
  });

  it('refuses to run in production (defensive guard on top of parseEnv)', () => {
    expect(() =>
      createMockRepositories({
        latencyMs: 0,
        env: parseEnv({
          EXPO_PUBLIC_APP_ENV: 'production',
          EXPO_PUBLIC_DATA_SOURCE: 'api',
        }),
      }),
    ).toThrow(/production/);
    expect(() =>
      parseEnv({ EXPO_PUBLIC_APP_ENV: 'production', EXPO_PUBLIC_DATA_SOURCE: 'mock' }),
    ).toThrow(/production/);
    expect(() =>
      createMockRepositories({ latencyMs: 0, env: parseEnv({ EXPO_PUBLIC_APP_ENV: 'staging' }) }),
    ).not.toThrow();
  });
});
