import type { Recommendation } from '@/domain';

import type {
  CupidRepository,
  ProfileRepository,
  RecommendationRepository,
  Repositories,
} from '../repositories';
import { me, pairs, recommendations } from './fixtures';

export interface MockOptions {
  latencyMs?: number;
  pageSize?: number;
}

const DEFAULT_LATENCY_MS = 300;
const DEFAULT_PAGE_SIZE = 3;

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

export function createMockRepositories(options: MockOptions = {}): Repositories {
  const latency = options.latencyMs ?? DEFAULT_LATENCY_MS;
  const pageSize = options.pageSize ?? DEFAULT_PAGE_SIZE;
  const delay = () =>
    latency > 0 ? new Promise<void>((resolve) => setTimeout(resolve, latency)) : Promise.resolve();

  const recs: Recommendation[] = clone(recommendations);
  const evaluated: { pairId: string }[] = [];

  const cupid: CupidRepository = {
    async getPairs(cursor) {
      await delay();
      const start = cursor ? Number.parseInt(cursor, 10) : 0;
      if (!Number.isInteger(start) || start < 0) throw new Error(`Invalid cursor: ${cursor}`);
      const end = start + pageSize;
      return {
        items: clone(pairs.slice(start, end)),
        nextCursor: end < pairs.length ? String(end) : null,
      };
    },
    async submitEvaluation(input) {
      await delay();
      if (!pairs.some((x) => x.id === input.pairId)) return { accepted: false };
      evaluated.push({ pairId: input.pairId });
      return { accepted: true };
    },
  };

  const recommendationsRepo: RecommendationRepository = {
    async list() {
      await delay();
      return clone(recs);
    },
    async respond(id, decision) {
      await delay();
      const rec = recs.find((r) => r.id === id);
      if (!rec) throw new Error(`Recommendation not found: ${id}`);
      rec.status = decision;
      return clone(rec);
    },
  };

  const profile: ProfileRepository = {
    async getMe() {
      await delay();
      return clone(me);
    },
  };

  return { cupid, recommendations: recommendationsRepo, profile };
}
