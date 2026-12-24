// Servidor falso en memoria de la Fase 10 sobre `fakeApi` (solo pruebas). Compone con otras rutas
// falsas (`api.extra`) y cumple el contrato generado.
import type {
  BadgeView,
  Feedback,
  MyReputation,
  PublicCupidReputation,
  RankingEntry,
  ReputationHistory,
} from '@/contracts/api.generated';
import { apiError, NOW, UNHANDLED, type FakeApi } from '@/test/fakeApi';

export function myReputation(over: Partial<MyReputation> = {}): MyReputation {
  return {
    badgesEarned: 1,
    badgesTotal: 3,
    catalogVersion: 'badges-1',
    computedAt: NOW,
    level: 2,
    levelSince: NOW,
    message: 'connections_growing',
    paused: false,
    policyVersion: 'rep-1',
    progress: {
      fraction: 0.55,
      nextLevel: 3,
      requirements: [
        { id: 'recommendations', current: 8, target: 5, met: true },
        { id: 'connections', current: 1, target: 3, met: false },
        { id: 'quality', met: false },
      ],
    },
    ranking: {
      participating: false,
      eligible: false,
      missing: [],
      available: true,
      position: null,
      positionDelta: null,
    },
    recentBadges: [{ id: 'first_connection', earnedAt: NOW }],
    stats: { recommendations: 8, connections: 1, months: 1 },
    tier: 'good',
    trend: 'rising',
    ...over,
  };
}

const badge = (id: string, over: Partial<BadgeView>): BadgeView => ({
  id,
  category: 'experience',
  icon: 'link',
  name: id,
  description: `Descripción ${id}`,
  howTo: `Cómo ${id}`,
  earned: false,
  earnedAt: null,
  progress: null,
  ...over,
});

export const BADGES: BadgeView[] = [
  badge('first_connection', { name: 'Primera conexión', earned: true, earnedAt: NOW }),
  badge('good_eye', { name: 'Buen ojo', category: 'quality', icon: 'eye' }),
  badge('steady', {
    name: 'Constancia',
    category: 'consistency',
    icon: 'icono-desconocido',
    progress: 0.34,
  }),
];

export const HISTORY: ReputationHistory = {
  points: [
    { month: '2026-11', level: 1, tier: 'building' },
    { month: '2026-12', level: 2, tier: 'good' },
  ],
  levelChanges: [{ at: NOW, fromLevel: 1, toLevel: 2 }],
};

export function entry(
  position: number,
  firstName: string,
  over: Partial<RankingEntry> = {},
): RankingEntry {
  return {
    position,
    handle: `h-${firstName}`,
    firstName,
    level: 4,
    tier: 'high',
    featuredBadges: [],
    positionDelta: null,
    isNew: false,
    isMe: false,
    ...over,
  };
}

export interface FakeReputation {
  mine: MyReputation;
  history: ReputationHistory;
  badges: BadgeView[];
  ranking: RankingEntry[];
  available: boolean;
  pageSize: number;
  feedback: Record<string, Feedback>;
  cupids: Record<string, PublicCupidReputation>;
}

export function installFakeReputation(
  api: FakeApi,
  init: Partial<FakeReputation> = {},
): FakeReputation {
  const state: FakeReputation = {
    mine: myReputation(),
    history: HISTORY,
    badges: BADGES,
    ranking: [],
    available: true,
    pageSize: 4,
    feedback: {},
    cupids: {},
    ...init,
  };
  const previous = api.extra;
  api.extra = (method, path, body) => {
    const route = `${method} ${path}`;
    if (route === 'GET /cupid/reputation') return state.mine;
    if (route === 'GET /cupid/reputation/history') return state.history;
    if (route === 'PUT /cupid/reputation/ranking-participation') {
      const { participate } = body as { participate: boolean };
      state.mine = {
        ...state.mine,
        ranking: { ...state.mine.ranking, participating: participate },
      };
      return state.mine.ranking;
    }
    if (route === 'GET /cupid/badges') {
      return { catalogVersion: 'badges-1', items: state.badges };
    }
    const url = new URL(`http://x${path}`);
    if (method === 'GET' && url.pathname === '/cupid/ranking') {
      const from = Number(url.searchParams.get('cursor') ?? 0);
      const items = state.available ? state.ranking.slice(from, from + state.pageSize) : [];
      const end = from + state.pageSize;
      const me = state.ranking.find((e) => e.isMe);
      return {
        available: state.available,
        generatedAt: NOW,
        total: state.available ? state.ranking.length : 0,
        items,
        nextCursor: state.available && end < state.ranking.length ? String(end) : null,
        me: me && state.available ? { position: me.position, handle: me.handle } : null,
      };
    }
    const cupid = /^\/cupid\/ranking\/([^/]+)$/.exec(path)?.[1];
    if (method === 'GET' && cupid) {
      const found = state.cupids[decodeURIComponent(cupid)];
      if (!found) throw apiError(404, 'cupid_not_found');
      return found;
    }
    const match = /^\/matches\/([^/]+)\/recommendation-feedback$/.exec(path)?.[1];
    if (match) {
      if (method === 'PUT') state.feedback[match] = (body as { value: Feedback }).value;
      return { value: state.feedback[match] ?? null, updatedAt: null };
    }
    return previous ? previous(method, path, body) : UNHANDLED;
  };
  return state;
}
