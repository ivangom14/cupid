// API falsa en memoria para las pruebas de los repositorios `api` (Fase 4): implementa lo justo de
// `/me/*` y `/catalog/localities` con el mismo contrato (tipos generados). Permite inyectar fallos.
import type {
  CupidAssignment,
  CupidAssignmentBatch,
  LocalityOption,
  PairMember,
  PairQuip,
  MyProfile,
  OnboardingDraft,
  PhotoMeta,
  PhotoUpload,
} from '@/contracts/api.generated';
import type { ApiTransport } from '@/data/api';
import { AuthError } from '@/domain/auth/types';

export const BASE = 'https://api.example.test';
export const NOW = '2026-12-10T10:00:00.000Z';
export const EXPIRES = '2026-12-10T16:00:00.000Z';

export function emptyProfile(overrides: Partial<MyProfile> = {}): MyProfile {
  return {
    about: { bio: '', interests: [], occupation: null },
    ageVerified: false,
    basics: { birthDate: '1995-06-15', city: null, firstName: null, gender: null },
    completeness: {
      cupidReady: false,
      missingRecommended: [],
      missingRequired: ['first_name'],
      percent: 0,
      seekingReady: false,
    },
    declaredAge: 31,
    eligibility: {
      accountActive: true,
      ageConfirmed: true,
      blockers: ['seeking_off'],
      consentGranted: false,
      eligible: false,
      profileComplete: false,
      seekingRequested: false,
      visible: false,
    },
    photoCount: 0,
    preferences: null,
    profileStatus: 'not_started',
    roles: { cupid: true, seeking: false },
    updatedAt: null,
    version: 1,
    ...overrides,
  };
}

export function photoMeta(id: string, position: number, over: Partial<PhotoMeta> = {}): PhotoMeta {
  return {
    byteSize: 12_345,
    createdAt: NOW,
    crop: null,
    height: 1280,
    id,
    mimeType: 'image/webp',
    moderationStatus: 'not_reviewed',
    position,
    processingStatus: 'ready',
    urls: {
      full: `/api/v1/media/photos/${id}/full?exp=1&sig=a`,
      thumb: `/api/v1/media/photos/${id}/thumb?exp=1&sig=a`,
    },
    urlsExpireAt: EXPIRES,
    width: 960,
    ...over,
  };
}

export const apiError = (status: number, code: string, extra: Record<string, unknown> = {}) =>
  new AuthError({ kind: 'api', status, code: code as never, ...extra });

/** Miembro de pareja de la API falsa (Fase 5): sin identificadores, solo lo que el contrato permite. */
export function pairMember(
  slot: 'first' | 'second',
  firstName: string,
  over: Partial<PairMember> = {},
  photoCount = 1,
  tag = 'x',
): PairMember {
  return {
    age: 30,
    bio: `Bio de ${firstName}.`,
    city: 'Madrid',
    firstName,
    interests: ['nature'] as PairMember['interests'],
    occupation: 'Diseñadora',
    photos: Array.from({ length: photoCount }, (_, position) => ({
      crop: null,
      height: 1280,
      position,
      urls: {
        full: `/api/v1/media/assignments/${tag}/${slot}/${position}/full?exp=1&sig=a`,
        thumb: `/api/v1/media/assignments/${tag}/${slot}/${position}/thumb?exp=1&sig=a`,
      },
      width: 960,
    })),
    slot,
    ...over,
  };
}

/** Asignación de la API falsa; vence en 30 min respecto al reloj real. */
export function assignment(
  id: string,
  names: [string, string] = ['Ana', 'Beto'],
  over: Partial<CupidAssignment> = {},
): CupidAssignment {
  return {
    assignedAt: NOW,
    expiresAt: new Date(Date.now() + 30 * 60_000).toISOString(),
    first: pairMember('first', names[0], {}, 1, id),
    id,
    mediaExpiresAt: new Date(Date.now() + 15 * 60_000).toISOString(),
    second: pairMember('second', names[1], {}, 1, id),
    quip: { text: `Ocurrencia de ejemplo ${id}`, source: 'generated', retryAfterSeconds: null },
    status: 'assigned',
    viewedAt: null,
    ...over,
  };
}

export interface FakeCupid {
  /** Asignaciones aún no entregadas (el servidor las irá abriendo). */
  pool: CupidAssignment[];
  open: CupidAssignment[];
  maxOpen: number;
  /** Ids que el servidor responde con 410 al tocarlos (y cierra): como un servidor real. */
  gone: Record<string, 'assignment_expired' | 'assignment_unavailable'>;
  /** Evaluaciones registradas (el servidor es la fuente de los contadores). */
  evaluations: { operationId: string; assignmentId: string; decision: 'fit' | 'no_fit' }[];
  /** Respuesta de `…/quip` por asignación (sin ella, una frase generada). */
  quips: Record<string, PairQuip>;
}

/** Valor que devuelve `extra` cuando la ruta no es suya. */
export const UNHANDLED = Symbol('unhandled');

export interface Call {
  method: string;
  path: string;
  body?: unknown;
}

export interface FakeApi {
  transport: ApiTransport;
  calls: Call[];
  uploads: { path: string; mimeType: string; size: number }[];
  profile: MyProfile;
  photos: PhotoMeta[];
  draft: OnboardingDraft | null;
  localities: LocalityOption[];
  cupid: FakeCupid;
  /** Rutas adicionales (p. ej. Fase 7): devuelve `UNHANDLED` si no son suyas. */
  extra?: (method: string, path: string, body: unknown) => unknown;
  /** Falla la próxima petición cuyo `METHOD ruta` empiece por `match`. */
  failNext(match: string, error: unknown): void;
  /** Retiene la respuesta de las peticiones que empiecen por `match` hasta llamar a `release`. */
  hold(match: string): { release: () => void };
  /** Progreso emitido por la subida (por defecto 0,5 y 1). */
  uploadProgress: number[];
  /** Si es true, la subida no termina hasta que se aborte la señal. */
  uploadHangs: boolean;
}

export function createFakeApi(initial: Partial<FakeApi> = {}): FakeApi {
  const failures: { match: string; error: unknown }[] = [];
  const holds: { match: string; promise: Promise<void> }[] = [];
  const replacing = new Map<string, string>();
  const api: FakeApi = {
    calls: [],
    uploads: [],
    profile: emptyProfile(),
    photos: [],
    draft: null,
    localities: [
      { id: '28079', name: 'Madrid', province: 'Madrid' },
      { id: '08019', name: 'Barcelona', province: 'Barcelona' },
    ],
    cupid: { pool: [], open: [], maxOpen: 3, gone: {}, evaluations: [], quips: {} },
    uploadProgress: [0.5, 1],
    uploadHangs: false,
    failNext: (match, error) => void failures.push({ match, error }),
    hold: (match) => {
      let release!: () => void;
      const promise = new Promise<void>((r) => (release = r));
      holds.push({ match, promise });
      return { release };
    },
    transport: undefined as unknown as ApiTransport,
    ...initial,
  };

  const touch = () => {
    api.profile = {
      ...api.profile,
      photoCount: api.photos.length,
      version: api.profile.version + 1,
      updatedAt: NOW,
    };
  };

  // Sin `previewNavigation` (retirado en la Fase 6): el cast cubre contratos aún sin regenerar.
  const batch = (exhausted: boolean) =>
    ({
      exhausted,
      items: api.cupid.open,
      maxOpen: api.cupid.maxOpen,
    }) as CupidAssignmentBatch;
  const counts = () => {
    const ev = api.cupid.evaluations;
    const fits = ev.filter((e) => e.decision === 'fit').length;
    return { evaluated: ev.length, fits, noFits: ev.length - fits };
  };
  const receipt = (e: FakeCupid['evaluations'][number], replayed: boolean) => ({
    assignmentId: e.assignmentId,
    decision: e.decision,
    operationId: e.operationId,
    recordedAt: NOW,
    replayed,
    activity: counts(),
  });
  const handleCupid = (method: string, path: string, body: unknown): unknown => {
    const c = api.cupid;
    if (method === 'GET' && path === '/cupid/activity') {
      const t = counts();
      return {
        dailyLimit: 300,
        remainingToday: 300 - t.evaluated,
        lastEvaluatedAt: t.evaluated ? NOW : null,
        totals: t,
        today: t,
        last7Days: t,
        last30Days: t,
        recentDays: [{ day: NOW.slice(0, 10), ...t }],
      };
    }
    if (method === 'GET' && path.startsWith('/cupid/evaluations/operations/')) {
      const op = decodeURIComponent(path.split('/').pop() ?? '');
      const found = c.evaluations.find((e) => e.operationId === op);
      if (!found) throw apiError(404, 'operation_not_found');
      return receipt(found, true);
    }
    if (method === 'GET' && path.startsWith('/cupid/evaluations')) {
      return {
        items: c.evaluations.map((e, i) => ({
          id: `h${i}`,
          decision: e.decision,
          evaluatedAt: NOW,
        })),
        nextCursor: null,
      };
    }
    // Como el servidor real: las vencidas se cierran al consultar.
    c.open = c.open.filter((a) => Date.parse(a.expiresAt) > Date.now());
    if (method === 'GET' && path === '/cupid/assignments') return batch(false);
    if (method === 'POST' && path === '/cupid/assignments') {
      const want = Math.min((body as { want?: number }).want ?? 1, c.maxOpen);
      while (c.open.length < want && c.pool.length > 0) c.open.push(c.pool.shift()!);
      return batch(c.open.length < want);
    }
    const m = /^\/cupid\/assignments\/([^/]+)(\/view|\/evaluation|\/quip)?$/.exec(path);
    const assignmentId = decodeURIComponent(m?.[1] ?? '');
    if (method === 'POST' && m?.[2] === '/evaluation') {
      const req = body as { decision: 'fit' | 'no_fit'; operationId: string };
      const same = c.evaluations.find((e) => e.operationId === req.operationId);
      if (same) {
        if (same.assignmentId !== assignmentId) throw apiError(409, 'operation_id_reused');
        return receipt(same, true);
      }
      if (c.evaluations.some((e) => e.assignmentId === assignmentId)) {
        throw apiError(409, 'evaluation_conflict');
      }
    }
    const found = c.open.find((a) => a.id === assignmentId);
    if (!m || !found) throw apiError(404, 'assignment_not_found');
    const gone = c.gone[found.id];
    if (gone) {
      c.open = c.open.filter((a) => a !== found);
      throw apiError(410, gone);
    }
    if (method === 'GET' && !m[2]) return found;
    if (method === 'GET' && m[2] === '/quip') {
      return (
        c.quips[found.id] ?? {
          text: `Frase pedida ${found.id}`,
          source: 'generated',
          retryAfterSeconds: null,
        }
      );
    }
    if (method === 'POST' && m[2] === '/view') {
      found.viewedAt = found.viewedAt ?? NOW;
      found.status = 'viewed';
      return found;
    }
    if (method === 'POST' && m[2] === '/evaluation') {
      const req = body as { decision: 'fit' | 'no_fit'; operationId: string };
      const e = { operationId: req.operationId, assignmentId: found.id, decision: req.decision };
      c.evaluations.push(e);
      c.open = c.open.filter((a) => a !== found);
      return receipt(e, false);
    }
    throw new Error(`fakeApi: unhandled ${method} ${path}`);
  };

  const handle = (method: string, path: string, body: unknown): unknown => {
    const route = `${method} ${path}`;
    if (route === 'GET /me/profile') return api.profile;
    if (route === 'PATCH /me/profile') {
      const b = body as {
        expectedVersion?: number | null;
        basics?: { firstName?: string; cityId?: string | null; gender?: string | null };
        about?: MyProfile['about'];
      };
      if (b.expectedVersion != null && b.expectedVersion !== api.profile.version) {
        throw apiError(409, 'version_conflict', { currentVersion: api.profile.version });
      }
      const city = api.localities.find((l) => l.id === b.basics?.cityId) ?? null;
      api.profile = {
        ...api.profile,
        profileStatus: 'incomplete',
        basics: {
          ...api.profile.basics,
          firstName: b.basics?.firstName ?? null,
          city,
          gender: (b.basics?.gender as MyProfile['basics']['gender']) ?? null,
        },
        about: b.about ?? api.profile.about,
      };
      touch();
      return api.profile;
    }
    if (route === 'PUT /me/roles') {
      api.profile = { ...api.profile, roles: body as MyProfile['roles'] };
      touch();
      return api.profile;
    }
    if (route === 'PUT /me/preferences') {
      const b = body as MyProfile['preferences'] & { expectedVersion?: number | null };
      api.profile = {
        ...api.profile,
        preferences: { ...(b as NonNullable<MyProfile['preferences']>), version: 1 },
      };
      touch();
      return api.profile;
    }
    if (route === 'GET /me/onboarding-draft') return { draft: api.draft };
    if (route === 'PUT /me/onboarding-draft') {
      const b = body as { step: OnboardingDraft['step']; values: OnboardingDraft['values'] };
      api.draft = {
        step: b.step,
        values: b.values,
        revision: (api.draft?.revision ?? 0) + 1,
        updatedAt: NOW,
      };
      return api.draft;
    }
    if (route === 'DELETE /me/onboarding-draft') {
      api.draft = null;
      return undefined;
    }
    if (route === 'GET /me/photos') return api.photos;
    if (route === 'POST /me/photos/uploads') {
      const b = body as { clientUploadId: string; replacesPhotoId?: string | null };
      const existing = api.photos.find((p) => p.id === `photo-for-${b.clientUploadId}`);
      if (existing) {
        const reply: PhotoUpload = {
          expiresAt: EXPIRES,
          photo: existing,
          photoId: existing.id,
          status: 'ready',
          uploadPath: `/api/v1/me/photos/${existing.id}/content`,
        };
        return reply;
      }
      if (!b.replacesPhotoId && api.photos.length >= 6) throw apiError(409, 'photo_limit_reached');
      if (b.replacesPhotoId) replacing.set(`photo-for-${b.clientUploadId}`, b.replacesPhotoId);
      const reply: PhotoUpload = {
        expiresAt: EXPIRES,
        photo: null,
        photoId: `photo-for-${b.clientUploadId}`,
        status: 'pending_upload',
        uploadPath: `/api/v1/me/photos/photo-for-${b.clientUploadId}/content`,
      };
      return reply;
    }
    const photoId = /^\/me\/photos\/([^/]+)$/.exec(path)?.[1];
    if (method === 'PATCH' && photoId) {
      const found = api.photos.find((p) => p.id === photoId);
      if (!found) throw apiError(404, 'not_found');
      const updated = { ...found, crop: (body as { crop: PhotoMeta['crop'] }).crop };
      api.photos = api.photos.map((p) => (p.id === photoId ? updated : p));
      return updated;
    }
    if (method === 'DELETE' && photoId) {
      if (!api.photos.some((p) => p.id === photoId)) return undefined;
      api.photos = api.photos
        .filter((p) => p.id !== photoId)
        .map((p, i) => ({ ...p, position: i }));
      touch();
      return undefined;
    }
    if (route === 'PUT /me/photos/order') {
      const ids = (body as { photoIds: string[] }).photoIds;
      api.photos = ids.map((id, i) => ({
        ...(api.photos.find((p) => p.id === id) as PhotoMeta),
        position: i,
      }));
      return api.photos;
    }
    const extra = api.extra?.(method, path, body);
    if (extra !== UNHANDLED && api.extra) return extra;
    if (path.startsWith('/cupid/')) return handleCupid(method, path, body);
    if (method === 'GET' && path.startsWith('/catalog/localities')) {
      const q = new URL(`http://x${path}`).searchParams.get('q')?.toLowerCase() ?? '';
      return api.localities.filter((l) => l.name.toLowerCase().startsWith(q));
    }
    throw new Error(`fakeApi: unhandled ${route}`);
  };

  api.transport = {
    absoluteUrl: (path) => (path.startsWith('http') ? path : `${BASE}${path}`),
    loadBlob: () => Promise.resolve({ size: 4321 } as Blob),
    request: async <T>(spec: { method: string; path: string; body?: unknown }) => {
      const route = `${spec.method} ${spec.path}`;
      api.calls.push({ method: spec.method, path: spec.path, body: spec.body });
      const hold = holds.find((h) => route.startsWith(h.match));
      if (hold) await hold.promise;
      const at = failures.findIndex((f) => route.startsWith(f.match));
      if (at >= 0) throw failures.splice(at, 1)[0]!.error;
      return handle(spec.method, spec.path, spec.body) as T;
    },
    upload: async <T>(spec: {
      path: string;
      mimeType: string;
      blob?: Blob;
      onProgress?: (f: number) => void;
      signal?: AbortSignal;
    }) => {
      api.calls.push({ method: 'PUT', path: spec.path });
      api.uploads.push({ path: spec.path, mimeType: spec.mimeType, size: spec.blob?.size ?? 0 });
      const failure = failures.findIndex((f) => `PUT ${spec.path}`.startsWith(f.match));
      if (failure >= 0) throw failures.splice(failure, 1)[0]!.error;
      if (api.uploadHangs) {
        await new Promise<void>((_, reject) => {
          spec.signal?.addEventListener('abort', () => reject(new AuthError({ kind: 'network' })));
        });
      }
      for (const f of api.uploadProgress) spec.onProgress?.(f);
      const id = /\/me\/photos\/([^/]+)\/content/.exec(spec.path)?.[1] ?? 'x';
      const replaced = replacing.get(id);
      const at = replaced ? api.photos.findIndex((p) => p.id === replaced) : -1;
      const meta = photoMeta(id, at >= 0 ? at : api.photos.length);
      api.photos =
        at >= 0 ? api.photos.map((p, i) => (i === at ? meta : p)) : [...api.photos, meta];
      touch();
      return meta as T;
    },
  };
  return api;
}
