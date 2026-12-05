import { createMockRepositories } from './mockRepositories';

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
    expect(seen.length).toBeGreaterThanOrEqual(8);
    expect(new Set(seen).size).toBe(seen.length);
    expect(pages).toBe(Math.ceil(seen.length / 4));
  });

  it('only exposes synthetic adult profiles', async () => {
    const { cupid } = createMockRepositories({ latencyMs: 0, pageSize: 100 });
    const page = await cupid.getPairs();
    for (const pair of page.items) {
      for (const p of [pair.first, pair.second]) {
        expect(p.isSynthetic).toBe(true);
        expect(p.age).toBeGreaterThanOrEqual(22);
        expect(p.age).toBeLessThanOrEqual(45);
      }
    }
  });

  it('accepts evaluations for known pairs and rejects unknown ones', async () => {
    const { cupid } = createMockRepositories({ latencyMs: 0 });
    const { items } = await cupid.getPairs();
    const id = items[0]!.id;
    await expect(
      cupid.submitEvaluation({ pairId: id, verdict: 'fit', reasons: ['values'] }),
    ).resolves.toEqual({ accepted: true });
    await expect(
      cupid.submitEvaluation({ pairId: 'nope', verdict: 'fit', reasons: [] }),
    ).resolves.toEqual({ accepted: false });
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
});
