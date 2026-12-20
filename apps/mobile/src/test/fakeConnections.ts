// Servidor falso en memoria de la Fase 7 (recomendaciones, decisiones, conexiones e impacto) sobre
// `fakeApi`. Cumple el contrato generado: recibos idempotentes por `operationId`, 409/410 con sus
// códigos y match solo cuando el servidor lo crea. No inventa reglas: las mínimas para probar la app.
import type {
  ConnectionReceipt,
  ConnectionSpark,
  MatchDetail,
  MatchSummary,
  PersonProfile,
  Recommendation,
  RecommendationEligibility,
  RecommendationState,
} from '@/contracts/api.generated';

import { UNHANDLED, apiError, type FakeApi, NOW } from './fakeApi';

export interface FakeRec {
  id: string;
  name: string;
  state: RecommendationState;
  /** El servidor permite deshacer (última decisión dentro de la ventana). */
  undoable: boolean;
  recovered: boolean;
  /** La otra persona ya aceptó: la próxima aceptación propia crea el match. */
  otherInterested: boolean;
  /** 410 al tocarla. */
  gone?: 'recommendation_expired' | 'recommendation_unavailable';
  sparks: ConnectionSpark[];
}

export interface FakeMatch {
  id: string;
  name: string;
  status: 'active' | 'ended' | 'unavailable';
  celebrate: boolean;
  /** `chat.available` del detalle (Fase 9); por defecto `false`. */
  chat?: boolean;
}

export interface FakeConnections {
  eligibility: RecommendationEligibility;
  recs: FakeRec[];
  matches: FakeMatch[];
  operations: Map<string, ConnectionReceipt>;
  celebratedCalls: string[];
  impact: { connections: number; supportedPairs: number; recommendations: number };
  /** La ventana para deshacer sigue abierta (el servidor decide `canUndo`). */
  undoWindowOpen: boolean;
  /** Cuántas peticiones de decisión llegaron (incluidos reintentos). */
  decisionCalls: number;
}

export function fakeRec(id: string, name: string, over: Partial<FakeRec> = {}): FakeRec {
  return {
    id,
    name,
    state: 'pending',
    undoable: false,
    recovered: false,
    otherInterested: false,
    sparks: [{ id: 'hiking', kind: 'interest', label: 'Senderismo' }],
    ...over,
  };
}

const person = (name: string, tag: string): PersonProfile => ({
  age: 31,
  bio: `Bio de ${name}.`,
  city: 'Madrid',
  firstName: name,
  interests: ['hiking'] as PersonProfile['interests'],
  lifestyle: [],
  occupation: null,
  photos: [
    {
      crop: null,
      height: 1280,
      position: 0,
      urls: {
        full: `/api/v1/media/connections/recommendations/${tag}/other/0/full?exp=1&sig=a`,
        thumb: `/api/v1/media/connections/recommendations/${tag}/other/0/thumb?exp=1&sig=a`,
      },
      width: 960,
    },
  ],
  prompts: [],
  traits: [],
});

const apiRec = (r: FakeRec, windowOpen = true): Recommendation => ({
  availableAt: NOW,
  canRecover: r.state === 'declined' && !(r.undoable && windowOpen) && !r.recovered,
  canUndo: r.state !== 'pending' && r.undoable && windowOpen,
  canWithdraw: r.state === 'interested',
  decidedAt: r.state === 'pending' ? null : NOW,
  expiresAt: new Date(Date.now() + 86_400_000).toISOString(),
  id: r.id,
  mediaExpiresAt: new Date(Date.now() + 600_000).toISOString(),
  origin: 'community',
  person: person(r.name, r.id),
  sparks: r.sparks,
  state: r.state,
  viewedAt: null,
});

const summary = (m: FakeMatch): MatchSummary => ({
  celebrate: m.celebrate,
  createdAt: NOW,
  id: m.id,
  mediaExpiresAt: new Date(Date.now() + 600_000).toISOString(),
  person: {
    age: 31,
    city: 'Madrid',
    firstName: m.name,
    photo: person(m.name, m.id).photos[0]!,
  },
  status: m.status,
});

const detail = (m: FakeMatch): MatchDetail => ({
  chat: { available: m.chat === true },
  createdAt: NOW,
  id: m.id,
  mediaExpiresAt: new Date(Date.now() + 600_000).toISOString(),
  person: m.status === 'active' ? person(m.name, m.id) : null,
  sparks: [{ id: 'hiking', kind: 'interest', label: 'Senderismo' }],
  status: m.status,
});

/** Instala las rutas de la Fase 7 en la API falsa y devuelve su estado manipulable. */
export function installFakeConnections(
  api: FakeApi,
  init: Partial<Pick<FakeConnections, 'eligibility' | 'recs' | 'matches'>> = {},
): FakeConnections {
  const state: FakeConnections = {
    eligibility: 'ready',
    recs: [],
    matches: [],
    operations: new Map(),
    celebratedCalls: [],
    impact: { connections: 0, supportedPairs: 0, recommendations: 0 },
    decisionCalls: 0,
    undoWindowOpen: true,
    ...init,
  };
  const receipt = (
    kind: ConnectionReceipt['kind'],
    operationId: string,
    r: FakeRec | null,
    matchId: string | null,
    replayed = false,
  ): ConnectionReceipt => ({
    kind,
    matchId,
    matchStatus: matchId ? 'active' : null,
    operationId,
    recommendationId: r?.id ?? null,
    recordedAt: NOW,
    replayed,
    state: r?.state ?? null,
  });
  const find = (id: string) => {
    const r = state.recs.find((x) => x.id === id);
    if (!r) throw apiError(404, 'recommendation_not_found');
    if (r.gone) throw apiError(410, r.gone);
    return r;
  };

  api.extra = (method, path, body) => {
    if (
      method === 'GET' &&
      path.startsWith('/recommendations') &&
      !/\/recommendations\/./.test(path)
    ) {
      const ready = state.eligibility === 'ready';
      const open = state.recs.filter(
        (r) => !r.gone && !state.matches.some((m) => m.id === `m-${r.id}`),
      );
      return {
        eligibility: state.eligibility,
        hasMore: false,
        items: ready
          ? open.filter((r) => r.state === 'pending').map((r) => apiRec(r, state.undoWindowOpen))
          : [],
        reviewed: ready
          ? open.filter((r) => r.state !== 'pending').map((r) => apiRec(r, state.undoWindowOpen))
          : [],
        pendingCelebrations: state.matches.filter((m) => m.celebrate).length,
      };
    }
    const rm = /^\/recommendations\/([^/]+)\/(view|decision|undo|withdraw|recover)$/.exec(path);
    if (method === 'POST' && rm) {
      const r = find(decodeURIComponent(rm[1]!));
      const action = rm[2]!;
      if (action === 'view') return apiRec(r, state.undoWindowOpen);
      const req = body as { operationId: string; decision?: 'interested' | 'declined' };
      const known = state.operations.get(req.operationId);
      if (known) return { ...known, replayed: true };
      state.decisionCalls += 1;
      let matchId: string | null = null;
      if (action === 'decision') {
        const wanted = req.decision!;
        if (r.state !== 'pending' && r.state !== wanted) throw apiError(409, 'decision_conflict');
        r.state = wanted;
        r.undoable = true;
        if (wanted === 'interested' && r.otherInterested) {
          matchId = `m-${r.id}`;
          state.matches.push({ id: matchId, name: r.name, status: 'active', celebrate: true });
        }
      } else {
        if (state.matches.some((m) => m.id === `m-${r.id}`)) {
          throw apiError(409, 'already_matched', { matchId: `m-${r.id}` });
        }
        if (action === 'undo' && !(r.state !== 'pending' && r.undoable && state.undoWindowOpen)) {
          throw apiError(409, 'undo_not_allowed');
        }
        if (action === 'withdraw' && r.state !== 'interested')
          throw apiError(409, 'undo_not_allowed');
        if (
          action === 'recover' &&
          !(r.state === 'declined' && !(r.undoable && state.undoWindowOpen) && !r.recovered)
        ) {
          throw apiError(409, 'undo_not_allowed');
        }
        if (action === 'recover') r.recovered = true;
        r.state = 'pending';
        r.undoable = false;
      }
      const out = receipt(
        action === 'decision' ? 'decide' : (action as 'undo'),
        req.operationId,
        r,
        matchId,
      );
      state.operations.set(req.operationId, out);
      return out;
    }
    const om = /^\/connections\/operations\/(.+)$/.exec(path);
    if (method === 'GET' && om) {
      const known = state.operations.get(decodeURIComponent(om[1]!));
      if (!known) throw apiError(404, 'operation_not_found');
      return { ...known, replayed: true };
    }
    if (method === 'GET' && /^\/matches(\?.*)?$/.test(path)) {
      return {
        items: state.matches.filter((m) => m.status === 'active').map(summary),
        nextCursor: null,
      };
    }
    const mm = /^\/matches\/([^/]+)(\/celebrated|\/end)?$/.exec(path);
    if (mm) {
      const m = state.matches.find((x) => x.id === decodeURIComponent(mm[1]!));
      if (!m) throw apiError(404, 'match_not_found');
      if (method === 'GET' && !mm[2]) return detail(m);
      if (method === 'POST' && mm[2] === '/celebrated') {
        m.celebrate = false;
        state.celebratedCalls.push(m.id);
        return undefined;
      }
      if (method === 'POST' && mm[2] === '/end') {
        const req = body as { operationId: string };
        m.status = 'ended';
        const out = receipt('end_match', req.operationId, null, m.id);
        return { ...out, matchStatus: 'ended' };
      }
    }
    if (method === 'GET' && path === '/cupid/impact') {
      return {
        attributionVersion: 'att-1',
        evaluated: 12,
        fits: 5,
        ...state.impact,
      };
    }
    return UNHANDLED;
  };
  return state;
}
