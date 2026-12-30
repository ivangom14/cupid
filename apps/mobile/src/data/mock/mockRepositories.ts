import AsyncStorage from '@react-native-async-storage/async-storage';

import { type Env, getEnv } from '@/config/env';
import type { StorageScope } from '@/domain/auth/types';
import type { EvaluationInput, Recommendation, RecommendationStatus } from '@/domain';

import type {
  CupidRepository,
  ProfileRepository,
  RecommendationRepository,
  Repositories,
} from '../repositories';
import { scopedKey } from '../storageScope';
import { FIXTURE_SCOPE } from './scope';
import { me, pairs, recommendations } from './fixtures';
import { createMockMyProfileRepository } from './myProfileRepository';
import { createMockSafetyRepository } from './mockSafetyRepository';

export interface MockOptions {
  /** Ámbito de almacenamiento local (por defecto demo). */
  scope?: StorageScope;
  latencyMs?: number;
  pageSize?: number;
  /** Persistir las decisiones de «Para ti» en AsyncStorage (por defecto true). */
  persist?: boolean;
  /** Entorno a comprobar (por defecto `getEnv()`); inyectable para pruebas. */
  env?: Pick<Env, 'appEnv'>;
}

export const RECOMMENDATIONS_STORAGE_KEY = 'demo.recommendations.v1';

const DEFAULT_LATENCY_MS = 300;
const DEFAULT_PAGE_SIZE = 3;

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

const isDecision = (v: unknown): v is RecommendationStatus =>
  v === 'accepted' || v === 'dismissed' || v === 'pending';

async function loadDecisions(scope: StorageScope): Promise<Record<string, RecommendationStatus>> {
  try {
    const raw = await AsyncStorage.getItem(scopedKey(scope, RECOMMENDATIONS_STORAGE_KEY));
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) return {};
    const out: Record<string, RecommendationStatus> = {};
    for (const [id, status] of Object.entries(parsed)) {
      if (isDecision(status)) out[id] = status;
    }
    return out;
  } catch {
    return {};
  }
}

export function createMockRepositories(options: MockOptions = {}): Repositories {
  // Defensa adicional a `parseEnv`: los datos sintéticos nunca se sirven en producción.
  if ((options.env ?? getEnv()).appEnv === 'production') {
    throw new Error('Mock repositories are not allowed when EXPO_PUBLIC_APP_ENV=production.');
  }
  const latency = options.latencyMs ?? DEFAULT_LATENCY_MS;
  const pageSize = options.pageSize ?? DEFAULT_PAGE_SIZE;
  const persist = options.persist ?? true;
  const scope = options.scope ?? FIXTURE_SCOPE;
  const delay = () =>
    latency > 0 ? new Promise<void>((resolve) => setTimeout(resolve, latency)) : Promise.resolve();

  const recs: Recommendation[] = clone(recommendations);
  const evaluated = new Map<string, EvaluationInput>();

  let loaded: Promise<void> | null = null;
  const ensureLoaded = (): Promise<void> => {
    loaded ??= persist
      ? loadDecisions(scope).then((decisions) => {
          for (const rec of recs) rec.status = decisions[rec.id] ?? rec.status;
        })
      : Promise.resolve();
    return loaded;
  };

  const saveDecisions = async () => {
    if (!persist) return;
    const decisions: Record<string, RecommendationStatus> = {};
    for (const rec of recs) if (rec.status !== 'pending') decisions[rec.id] = rec.status;
    try {
      await AsyncStorage.setItem(
        scopedKey(scope, RECOMMENDATIONS_STORAGE_KEY),
        JSON.stringify(decisions),
      );
    } catch {
      // La persistencia de la demo es best-effort.
    }
  };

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
      evaluated.set(input.pairId, clone(input));
      return { accepted: true };
    },
  };

  const recommendationsRepo: RecommendationRepository = {
    async list() {
      await ensureLoaded();
      await delay();
      // Más apoyo comunitario primero; `sort` es estable, así que el empate mantiene el orden base.
      return clone(
        [...recs].sort((a, b) => b.communitySupport.supporters - a.communitySupport.supporters),
      );
    },
    async respond(id, decision) {
      await ensureLoaded();
      await delay();
      const rec = recs.find((r) => r.id === id);
      if (!rec) throw new Error(`Recommendation not found: ${id}`);
      rec.status = decision; // `pending` revierte la decisión y se quita de lo persistido
      await saveDecisions();
      return clone(rec);
    },
  };

  const profile: ProfileRepository = {
    async getMe() {
      await delay();
      return clone(me);
    },
  };

  const myProfile = createMockMyProfileRepository({ delay, persist, scope });
  const safety = createMockSafetyRepository({ delay });

  return {
    cupid,
    recommendations: recommendationsRepo,
    profile,
    me: myProfile,
    safety,
    testReset: {
      async reset() {
        await myProfile.reset();
        safety.reset();
        evaluated.clear();
        for (const rec of recs) rec.status = 'pending';
        loaded = Promise.resolve();
        if (persist) {
          try {
            await AsyncStorage.removeItem(scopedKey(scope, RECOMMENDATIONS_STORAGE_KEY));
          } catch {
            // best-effort
          }
        }
      },
    },
  };
}
