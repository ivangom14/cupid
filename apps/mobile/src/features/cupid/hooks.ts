import { useInfiniteQuery, useMutation, useQuery } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type { EvaluationInput, PairQuip } from '@/domain';
import type { AssignedPair } from '@/domain/assignments';

import { ACTIVITY_KEY } from './evaluationQueue';

export function usePairs() {
  const { cupid } = useRepositories();
  return useInfiniteQuery({
    queryKey: ['cupid', 'pairs'],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => cupid.getPairs(pageParam),
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    staleTime: Infinity,
  });
}

export function useSubmitEvaluation() {
  const { cupid } = useRepositories();
  return useMutation({ mutationFn: (input: EvaluationInput) => cupid.submitEvaluation(input) });
}

/**
 * Actividad propia como Cupido (solo cuentas): siempre del servidor. La clave no lleva la cuenta
 * porque la caché global se vacía al cambiar de ámbito (`ScopedProviders`); los contadores solo
 * cambian con una confirmación del servidor (recibo de la evaluación o recarga).
 */
export function useCupidActivity(enabled = true) {
  const { cupidAssignments } = useRepositories();
  return useQuery({
    queryKey: ACTIVITY_KEY,
    queryFn: () =>
      cupidAssignments
        ? cupidAssignments.getActivity()
        : Promise.reject(new Error('No activity source.')),
    enabled: enabled && cupidAssignments !== undefined,
    staleTime: 30_000,
  });
}

/** Estado de la frase de la pareja tal como lo pinta la tarjeta. */
export type QuipView = { status: 'loading' } | { status: 'ready'; text: string };

/** Línea local y neutra si la frase no se puede obtener (nunca texto técnico). */
export const QUIP_UNAVAILABLE =
  'Hoy a la frase le ha dado vergüenza salir. La pareja, en cambio, está aquí.';

export const quipKey = (assignmentId: string) => ['cupid', 'quip', assignmentId] as const;

/**
 * Frase de una pareja asignada: la incluida en la asignación o, si falta, la que sirve
 * `…/quip`. Si el servidor pide reintentar (`retryAfterSeconds`), se vuelve a pedir UNA vez.
 * Sin pareja devuelve `undefined`. Montarlo también para la pareja siguiente la precarga.
 */
export function useQuip(pair: AssignedPair | null | undefined): QuipView | undefined {
  const { cupidAssignments } = useRepositories();
  const inline = pair?.quip ?? null;
  const id = pair?.assignmentId;
  const query = useQuery({
    queryKey: quipKey(id ?? ''),
    queryFn: (): Promise<PairQuip> =>
      cupidAssignments && id
        ? cupidAssignments.getQuip(id)
        : Promise.reject(new Error('No quip source.')),
    enabled: cupidAssignments !== undefined && id !== undefined && inline === null,
    staleTime: Infinity,
    retry: false,
    refetchInterval: (q) => {
      const after = q.state.data?.retryAfterSeconds;
      return after != null && q.state.dataUpdateCount < 2 ? Math.max(1, after) * 1000 : false;
    },
  });
  if (!pair) return undefined;
  const text = inline?.text ?? query.data?.text;
  if (text) return { status: 'ready', text };
  if (query.isError) return { status: 'ready', text: QUIP_UNAVAILABLE };
  return { status: 'loading' };
}
