// Servidor falso en memoria de la Fase 8 (bloqueos, denuncias, centro de seguridad y medidas) sobre
// `fakeApi`. Cumple el contrato generado. Se encadena con las rutas ya instaladas (Fase 7).
import type {
  BlockOut,
  Capability,
  CategoryOut,
  MeasureOut,
  MeasuresOut,
  ReportCategory,
  ReportOut,
  SafetyCenter,
  TargetKind,
  TargetRefIn,
} from '@/contracts/api.generated';

import { UNHANDLED, apiError, type FakeApi, NOW } from './fakeApi';

export const CENTER: SafetyCenter = {
  version: 'safety-center-1',
  draft: true,
  draftNotice: 'Borrador pendiente de revisión jurídica.',
  emergencyNotice: 'Si tú o alguien está en peligro inmediato, llama al 112.',
  norms: [{ id: 'respect', title: 'Respeto ante todo', body: 'Trata a las demás personas bien.' }],
  tips: [{ id: 'first_meeting', title: 'Antes de quedar', body: 'Queda en un lugar público.' }],
  helpLines: [
    {
      id: 'emergencies',
      title: 'Emergencias',
      body: 'Llama al 112.',
      phone: '112',
      emergency: true,
    },
    {
      id: 'gv',
      title: 'Violencia de género',
      body: 'Servicio 016.',
      phone: '016',
      emergency: false,
    },
  ],
};

const ALL: ReportCategory[] = [
  'fake_profile',
  'underage',
  'harassment',
  'threats',
  'hate',
  'inappropriate_photos',
  'sexual_content',
  'unauthorized_photos',
  'scam',
  'spam',
  'abusive_behaviour',
  'safety_risk',
  'impersonation',
  'extortion',
  'non_consensual_intimate',
  'child_sexual_exploitation',
  'other',
];

export interface FakeSafety {
  suspended: boolean;
  restricted: Capability[];
  blocks: BlockOut[];
  reports: ReportOut[];
  measures: MeasuresOut;
  /** Nombres por id de objetivo (el servidor los resuelve; el cliente nunca envía ids de cuenta). */
  names: Record<string, string>;
  /** Categorías por tipo de objetivo (si falta, todas). */
  categories: Partial<Record<TargetKind, ReportCategory[]>>;
  blockRequests: { target: TargetRefIn; operationId: string }[];
  reportRequests: {
    target: TargetRefIn;
    category: string;
    description?: string | null;
    operationId: string;
  }[];
  appealRequests: { measureId: string; statement?: string | null; operationId: string }[];
  /** Efecto del bloqueo en otras partes del servidor falso (p. ej. retirar la recomendación). */
  onBlock?: (target: TargetRefIn) => void;
  onReport?: (target: TargetRefIn) => void;
  pageSize: number;
}

export function measure(id: string, over: Partial<MeasureOut> = {}): MeasureOut {
  return {
    id,
    kind: 'warning',
    reason: 'spam',
    startsAt: NOW,
    endsAt: null,
    status: 'active',
    appealable: true,
    appeal: null,
    notice: 'Hemos revisado tu actividad y aplicado una medida.',
    ...over,
  };
}

export function installFakeSafety(api: FakeApi, init: Partial<FakeSafety> = {}): FakeSafety {
  const state: FakeSafety = {
    suspended: false,
    restricted: [],
    blocks: [],
    reports: [],
    measures: { items: [], hiddenPhotos: [], removedFields: [] },
    names: {},
    categories: {},
    blockRequests: [],
    reportRequests: [],
    appealRequests: [],
    pageSize: 50,
    ...init,
  };
  let seq = 0;
  const previous = api.extra;
  const nameOf = (t: TargetRefIn) => state.names[t.id] ?? null;

  api.extra = (method, path, body) => {
    const route = `${method} ${path}`;
    if (route === 'GET /safety/status') {
      return { suspended: state.suspended, restricted: state.restricted, policyVersion: 'p1' };
    }
    if (route === 'GET /safety/center') return CENTER;
    if (method === 'GET' && path.startsWith('/safety/blocks')) {
      const cursor = new URL(`http://x${path}`).searchParams.get('cursor');
      const start = cursor ? Number(cursor) : 0;
      const end = start + state.pageSize;
      return {
        items: state.blocks.slice(start, end),
        nextCursor: end < state.blocks.length ? String(end) : null,
      };
    }
    if (route === 'POST /safety/blocks') {
      const req = body as { target: TargetRefIn; operationId: string };
      state.blockRequests.push(req);
      const existing = state.blocks.find((b) => b.id === `op-${req.operationId}`);
      if (existing) return existing;
      seq += 1;
      const block: BlockOut = {
        id: `op-${req.operationId}`,
        createdAt: NOW,
        person: { firstName: nameOf(req.target) },
        source:
          req.target.kind === 'assignment_member'
            ? 'cupid_pair'
            : req.target.kind === 'match'
              ? 'connection'
              : 'recommendation',
      };
      state.blocks = [block, ...state.blocks];
      state.onBlock?.(req.target);
      return block;
    }
    const del = /^\/safety\/blocks\/([^/]+)$/.exec(path);
    if (method === 'DELETE' && del) {
      state.blocks = state.blocks.filter((b) => b.id !== decodeURIComponent(del[1]!));
      return undefined;
    }
    if (route === 'GET /reports/categories') {
      const out: CategoryOut[] = ALL.map((id) => ({
        id,
        targets:
          Object.keys(state.categories).length === 0
            ? (['assignment_member', 'recommendation', 'match', 'photo', 'profile'] as TargetKind[])
            : (Object.entries(state.categories)
                .filter(([, ids]) => ids?.includes(id))
                .map(([k]) => k) as TargetKind[]),
      })).filter((c) => c.targets.length > 0);
      return out;
    }
    if (route === 'POST /reports') {
      const req = body as FakeSafety['reportRequests'][number];
      state.reportRequests.push(req);
      seq += 1;
      const report: ReportOut = {
        id: `rep-${seq}`,
        category: req.category as ReportCategory,
        targetKind: req.target.kind,
        status: 'received',
        createdAt: NOW,
      };
      state.reports = [report, ...state.reports];
      state.onReport?.(req.target);
      return { id: report.id, status: 'received', createdAt: NOW };
    }
    if (method === 'GET' && path.startsWith('/reports')) {
      return { items: state.reports, nextCursor: null };
    }
    if (route === 'GET /me/measures') return state.measures;
    const ap = /^\/me\/measures\/([^/]+)\/appeal$/.exec(path);
    if (method === 'POST' && ap) {
      const measureId = decodeURIComponent(ap[1]!);
      const req = body as { statement?: string | null; operationId: string };
      state.appealRequests.push({ measureId, ...req });
      const found = state.measures.items.find((m) => m.id === measureId);
      if (!found) throw apiError(404, 'measure_not_found');
      if (found.appeal) throw apiError(409, 'appeal_exists');
      const appeal = { id: `ap-${measureId}`, status: 'pending' as const, createdAt: NOW };
      found.appeal = appeal;
      return appeal;
    }
    return previous ? previous(method, path, body) : UNHANDLED;
  };
  return state;
}
