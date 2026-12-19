import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback } from 'react';

import { useRepositories } from '@/data/DataSourceProvider';
import type { Recommendation } from '@/domain';
import type {
  ConnectionReceipt,
  RecommendationEligibility,
  RecommendationList,
  RevertKind,
} from '@/domain/connections';
import { getDecisionRunner } from '@/features/connections/decisionQueue';
import { CONNECTIONS_KEY, FEED_KEY, IMPACT_KEY } from '@/features/connections/hooks';

const KEY = ['recommendations'] as const;
/** Sin propuestas nuevas, el feed se vuelve a pedir cada minuto (solo en primer plano). */
const EMPTY_REFRESH_MS = 60_000;

export type RecommendationDecision = 'accepted' | 'dismissed' | 'pending';

export function useRecommendations() {
  const { recommendations } = useRepositories();
  return useQuery({ queryKey: KEY, queryFn: () => recommendations.list(), staleTime: Infinity });
}

export interface RecommendationsView {
  isPending: boolean;
  isError: boolean;
  refetch: () => void;
  /** Nuevas y revisadas juntas (la pantalla las separa por `status`). */
  items: Recommendation[];
  eligibility: RecommendationEligibility;
  pendingCelebrations: number;
  /** `true` = cuentas (servidor); `false` = demo local. */
  server: boolean;
}

/**
 * «Para ti» en ambas fuentes: demo ⇒ repositorio local (`recommendations`); cuentas ⇒ feed real del
 * servidor (`connections`), que decide la elegibilidad, el orden y lo que se puede deshacer.
 */
export function useRecommendationsView(): RecommendationsView {
  const { recommendations, connections } = useRepositories();
  const server = connections !== undefined;
  const demo = useQuery({
    queryKey: KEY,
    queryFn: () => recommendations.list(),
    staleTime: Infinity,
    enabled: !server,
  });
  const real = useQuery({
    queryKey: FEED_KEY,
    queryFn: () => connections!.getFeed(),
    enabled: server,
    staleTime: 15_000,
    refetchInterval: (query) => {
      const data = query.state.data;
      const empty =
        data?.eligibility === 'ready' && !data.items.some((r) => r.status === 'pending');
      return empty ? EMPTY_REFRESH_MS : false;
    },
  });
  const refetchReal = real.refetch;
  const refetchDemo = demo.refetch;
  const refetch = useCallback(
    () => void (server ? refetchReal() : refetchDemo()),
    [server, refetchReal, refetchDemo],
  );
  if (server) {
    return {
      isPending: real.isPending,
      isError: real.isError,
      refetch,
      items: real.data?.items ?? [],
      eligibility: real.data?.eligibility ?? 'ready',
      pendingCelebrations: real.data?.pendingCelebrations ?? 0,
      server,
    };
  }
  return {
    isPending: demo.isPending,
    isError: demo.isError,
    refetch,
    items: demo.data ?? [],
    eligibility: 'ready',
    pendingCelebrations: 0,
    server,
  };
}

/** Qué reversión corresponde a «volver a Nuevas» según lo que permite el servidor. */
export function revertKindOf(rec: Recommendation): RevertKind {
  if (rec.controls?.canUndo) return 'undo';
  return rec.status === 'accepted' ? 'withdraw' : 'recover';
}

/** Aplica el recibo del servidor al feed en caché (la recarga posterior corrige cualquier diferencia). */
export function applyReceipt(
  list: RecommendationList,
  receipt: ConnectionReceipt,
): RecommendationList {
  const id = receipt.recommendationId;
  if (!id || !receipt.state) return list;
  if (receipt.matchId) return { ...list, items: list.items.filter((r) => r.id !== id) };
  const state = receipt.state;
  const justDecided = receipt.kind === 'decide';
  return {
    ...list,
    items: list.items.map((r) =>
      r.id === id
        ? {
            ...r,
            status:
              state === 'interested' ? 'accepted' : state === 'declined' ? 'dismissed' : 'pending',
            controls: {
              canUndo: justDecided,
              canWithdraw: state === 'interested',
              canRecover: false,
            },
          }
        : r,
    ),
  };
}

export interface RespondResult {
  /** Recibo confirmado por el servidor (cuentas); `null` en la demo. */
  receipt: ConnectionReceipt | null;
  /** Propuesta actualizada (solo demo). */
  updated: Recommendation | null;
}

/**
 * Decisión sobre una propuesta. `pending` la devuelve a «Nuevas» (deshacer, retirar o recuperar).
 * Demo: local. Cuentas: el servidor confirma con un recibo (`operationId` idempotente); solo
 * entonces cambia la caché.
 */
export function useRespond() {
  const { recommendations, connections } = useRepositories();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({
      id,
      decision,
    }: {
      id: string;
      decision: RecommendationDecision;
    }): Promise<RespondResult> => {
      if (!connections) {
        return { receipt: null, updated: await recommendations.respond(id, decision) };
      }
      const runner = getDecisionRunner(connections);
      if (decision === 'accepted')
        return { receipt: await runner.decide(id, 'interested'), updated: null };
      if (decision === 'dismissed')
        return { receipt: await runner.decide(id, 'declined'), updated: null };
      const rec = qc.getQueryData<RecommendationList>(FEED_KEY)?.items.find((r) => r.id === id);
      return { receipt: await runner.revert(id, rec ? revertKindOf(rec) : 'undo'), updated: null };
    },
    onSuccess: ({ receipt, updated }) => {
      if (!receipt) {
        // Demo: la decisión local se refleja en la lista en caché.
        qc.setQueryData<Recommendation[]>(KEY, (old) =>
          old?.map((r) => (r.id === updated?.id ? updated : r)),
        );
        return;
      }
      qc.setQueryData<RecommendationList>(FEED_KEY, (old) => old && applyReceipt(old, receipt));
      void qc.invalidateQueries({ queryKey: FEED_KEY });
      if (receipt.matchId) {
        void qc.invalidateQueries({ queryKey: CONNECTIONS_KEY });
        void qc.invalidateQueries({ queryKey: IMPACT_KEY });
      }
    },
  });
}

/** Más apoyo comunitario primero; a igualdad se conserva el orden original (orden estable). */
export function sortBySupport(items: readonly Recommendation[]): Recommendation[] {
  return items
    .map((rec, position) => ({ rec, position }))
    .sort(
      (a, b) =>
        b.rec.communitySupport.supporters - a.rec.communitySupport.supporters ||
        a.position - b.position,
    )
    .map(({ rec }) => rec);
}
