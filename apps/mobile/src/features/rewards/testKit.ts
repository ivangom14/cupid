// Servidor falso en memoria de la Fase 11 sobre `fakeApi` (solo pruebas). Compone con otras rutas
// falsas (`api.extra`) y cumple el contrato generado.
import type {
  DiscoverPage,
  PublicCupidReputation,
  RewardGrantView,
  RewardsOverview,
  RewardView,
  SpotlightCupid,
} from '@/contracts/api.generated';
import { apiError, NOW, UNHANDLED, type FakeApi } from '@/test/fakeApi';

export function reward(id: string, over: Partial<RewardView> = {}): RewardView {
  return {
    id,
    name: `Recompensa ${id}`,
    category: 'recognition',
    kind: 'permanent',
    benefit: 'public_frame',
    benefitText: `Beneficio de ${id}`,
    description: `Descripción de ${id}`,
    howTo: `Condiciones de ${id}`,
    icon: 'sparkles',
    state: 'locked',
    public: true,
    repeatable: false,
    durationDays: null,
    timesUnlocked: 0,
    current: null,
    requirements: [{ kind: 'min_level', level: 3, met: false }],
    ...over,
  };
}

export function grant(id: string, over: Partial<RewardGrantView> = {}): RewardGrantView {
  return {
    id,
    rewardId: 'featured_frame',
    occurrence: 'once',
    state: 'unlocked',
    unlockedAt: NOW,
    startsAt: null,
    endsAt: null,
    revokedAt: null,
    revokeReason: null,
    seen: false,
    ...over,
  };
}

export function overview(over: Partial<RewardsOverview> = {}): RewardsOverview {
  return {
    catalogVersion: 'rewards-1',
    policyVersion: 'rwd-1',
    paused: false,
    onHold: false,
    level: 2,
    items: [reward('featured_frame', { name: 'Marco de Cupido destacado' })],
    activeCount: 0,
    unlockedCount: 0,
    nextReward: 'featured_frame',
    celebrate: [],
    spotlight: {
      participating: false,
      eligibleSections: [],
      featuredNow: null,
      missing: ['reward', 'participation'],
    },
    ...over,
  };
}

export function cupid(firstName: string, over: Partial<SpotlightCupid> = {}): SpotlightCupid {
  return {
    handle: `h-${firstName}`,
    firstName,
    level: 3,
    tier: 'high',
    featuredBadges: [],
    recognitions: [],
    ...over,
  };
}

export const EMPTY_DISCOVER: DiscoverPage = {
  available: false,
  generatedAt: null,
  nextRefreshAt: null,
  sections: [],
};

export interface FakeRewards {
  data: RewardsOverview;
  grants: RewardGrantView[];
  discover: DiscoverPage;
  cupids: Record<string, PublicCupidReputation>;
  pageSize: number;
  seen: string[];
}

export function installFakeRewards(api: FakeApi, init: Partial<FakeRewards> = {}): FakeRewards {
  const state: FakeRewards = {
    data: overview(),
    grants: [],
    discover: EMPTY_DISCOVER,
    cupids: {},
    pageSize: 3,
    seen: [],
    ...init,
  };
  const previous = api.extra;
  api.extra = (method, path, body) => {
    const route = `${method} ${path}`;
    const url = new URL(`http://x${path}`);
    if (route === 'GET /cupid/rewards') return state.data;
    if (method === 'GET' && url.pathname === '/cupid/rewards/history') {
      const from = Number(url.searchParams.get('cursor') ?? 0);
      const end = from + state.pageSize;
      return {
        items: state.grants.slice(from, end),
        nextCursor: end < state.grants.length ? String(end) : null,
      };
    }
    if (route === 'PUT /cupid/rewards/seen') {
      const { grantIds } = body as { grantIds: string[] };
      state.seen.push(...grantIds);
      state.data = {
        ...state.data,
        celebrate: state.data.celebrate.filter((g) => !grantIds.includes(g.id)),
      };
      return { acknowledged: grantIds.length };
    }
    const detail = /^\/cupid\/rewards\/([^/]+)$/.exec(path)?.[1];
    if (method === 'GET' && detail) {
      const found = state.data.items.find((r) => r.id === detail);
      if (!found) throw apiError(404, 'reward_not_found');
      return { reward: found, grants: state.grants.filter((g) => g.rewardId === detail) };
    }
    if (route === 'PUT /cupid/spotlight-participation') {
      const { participate } = body as { participate: boolean };
      state.data = {
        ...state.data,
        spotlight: {
          ...state.data.spotlight,
          participating: participate,
          missing: participate ? ['reward'] : ['reward', 'participation'],
        },
      };
      return state.data.spotlight;
    }
    if (route === 'GET /cupid/discover') return state.discover;
    const handle = /^\/cupid\/public\/([^/]+)$/.exec(path)?.[1];
    if (method === 'GET' && handle) {
      const found = state.cupids[decodeURIComponent(handle)];
      if (!found) throw apiError(404, 'cupid_not_found');
      return found;
    }
    return previous ? previous(method, path, body) : UNHANDLED;
  };
  return state;
}
