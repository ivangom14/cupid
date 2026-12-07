import { useCallback, useEffect, useRef, useState } from 'react';

import type { CandidatePair } from '@/domain';
import { useSession } from '@/session/SessionProvider';

import {
  canDecide,
  deckReducer,
  type DeckAction,
  initialDeckState,
  type DeckEvent,
  type DeckState,
} from './deckReducer';
import { usePairs, useRetractEvaluation, useSubmitEvaluation } from './hooks';

export type DeckResult = 'done' | 'ignored' | 'failed';
export type DeckStatus = 'loading' | 'error' | 'ready' | 'done';

const PREFETCH_AHEAD = 2;

/**
 * Estado de la baraja de Cupido. Gestos, botones y teclado llaman a la MISMA `decide`.
 * El bloqueo (`locked`) se lee de un espejo síncrono del reductor, de modo que dos llamadas
 * seguidas (botón + gesto + animación) nunca evalúan el mismo par dos veces.
 */
export function useEvaluationDeck() {
  const pairsQuery = usePairs();
  const submit = useSubmitEvaluation();
  const retract = useRetractEvaluation();
  const session = useSession();

  const stateRef = useRef<DeckState>(initialDeckState);
  const [state, setState] = useState<DeckState>(initialDeckState);
  const apply = useCallback((event: DeckEvent) => {
    stateRef.current = deckReducer(stateRef.current, event);
    setState(stateRef.current);
  }, []);

  const { data, hasNextPage, isFetchingNextPage, fetchNextPage, isError, isPending } = pairsQuery;
  /**
   * Pares ya evaluados antes de abrir Cupido (instantánea única al estar lista la sesión):
   * no reaparecen al recargar. Los evaluados durante la sesión siguen el flujo normal con deshacer.
   */
  const [hiddenIds, setHiddenIds] = useState<ReadonlySet<string> | null>(null);
  if (session.ready && hiddenIds === null) setHiddenIds(new Set(Object.keys(session.verdicts)));
  const sessionLoaded = hiddenIds !== null;
  const pairs: CandidatePair[] = (data?.pages.flatMap((p) => p.items) ?? []).filter(
    (p) => !hiddenIds?.has(p.id),
  );
  const pairsRef = useRef(pairs);
  useEffect(() => {
    pairsRef.current = pairs;
  });
  const current = pairs[state.index];
  const next = pairs[state.index + 1];

  useEffect(() => {
    if (
      sessionLoaded &&
      data &&
      !isError &&
      hasNextPage &&
      !isFetchingNextPage &&
      pairs.length - state.index <= PREFETCH_AHEAD
    ) {
      void fetchNextPage();
    }
  }, [
    sessionLoaded,
    data,
    isError,
    hasNextPage,
    isFetchingNextPage,
    fetchNextPage,
    pairs.length,
    state.index,
  ]);

  const { recordVerdict, retractVerdict } = session;

  const decide = useCallback(
    async (action: DeckAction): Promise<DeckResult> => {
      const before = stateRef.current;
      const pair = pairsRef.current[before.index];
      if (!pair || !canDecide(before, true)) return 'ignored';
      apply({ type: 'lock' });
      try {
        await submit.mutateAsync({ pairId: pair.id, verdict: action });
      } catch {
        apply({ type: 'unlock' });
        return 'failed';
      }
      recordVerdict(pair.id, action);
      apply({ type: 'advance', pairId: pair.id, action });
      return 'done';
    },
    [apply, recordVerdict, submit],
  );

  const undo = useCallback(async (): Promise<DeckResult> => {
    const before = stateRef.current;
    const last = before.history[before.history.length - 1];
    if (!last || before.locked) return 'ignored';
    apply({ type: 'lock' });
    try {
      await retract.mutateAsync(last.pairId);
    } catch {
      apply({ type: 'unlock' });
      return 'failed';
    }
    retractVerdict(last.pairId);
    apply({ type: 'undo' });
    return 'done';
  }, [apply, retract, retractVerdict]);

  /** Vuelve a recorrer todas las parejas (también las evaluadas antes): la actividad se conserva. */
  const restart = useCallback(() => {
    setHiddenIds(new Set());
    apply({ type: 'restart' });
  }, [apply]);

  let status: DeckStatus = 'ready';
  if (!sessionLoaded || isPending) status = 'loading';
  else if (!current && isError) status = 'error';
  else if (!current && hasNextPage) status = 'loading';
  else if (!current) status = 'done';

  return {
    status,
    current,
    next,
    canUndo: state.history.length > 0,
    locked: state.locked,
    decide,
    undo,
    restart,
    refetch: () => void pairsQuery.refetch(),
  };
}
