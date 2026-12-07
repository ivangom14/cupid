import { useCallback, useEffect, useRef, useState } from 'react';

import type { AffinityReason, CandidatePair } from '@/domain';
import { useSession } from '@/session/SessionProvider';

import {
  canDecide,
  deckReducer,
  initialDeckState,
  type DeckEvent,
  type DeckState,
} from './deckReducer';
import { usePairs, useRetractEvaluation, useSubmitEvaluation } from './hooks';
import type { DeckAction } from './swipe';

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
  const pairs: CandidatePair[] = data?.pages.flatMap((p) => p.items) ?? [];
  const pairsRef = useRef(pairs);
  useEffect(() => {
    pairsRef.current = pairs;
  });
  const current = pairs[state.index];
  const next = pairs[state.index + 1];

  useEffect(() => {
    if (
      data &&
      !isError &&
      hasNextPage &&
      !isFetchingNextPage &&
      pairs.length - state.index <= PREFETCH_AHEAD
    ) {
      void fetchNextPage();
    }
  }, [data, isError, hasNextPage, isFetchingNextPage, fetchNextPage, pairs.length, state.index]);

  const { recordVerdict, retractVerdict, recordSkip, retractSkip } = session;

  const decide = useCallback(
    async (action: DeckAction): Promise<DeckResult> => {
      const before = stateRef.current;
      const pair = pairsRef.current[before.index];
      if (!pair || !canDecide(before, true)) return 'ignored';
      apply({ type: 'lock' });
      if (action === 'skip') {
        recordSkip();
      } else {
        try {
          await submit.mutateAsync({ pairId: pair.id, verdict: action, reasons: before.reasons });
        } catch {
          apply({ type: 'unlock' });
          return 'failed';
        }
        recordVerdict(pair.id, action);
      }
      apply({ type: 'advance', pairId: pair.id, action });
      return 'done';
    },
    [apply, recordSkip, recordVerdict, submit],
  );

  const undo = useCallback(async (): Promise<DeckResult> => {
    const before = stateRef.current;
    const last = before.history[before.history.length - 1];
    if (!last || before.locked) return 'ignored';
    apply({ type: 'lock' });
    if (last.action === 'skip') {
      retractSkip();
    } else {
      try {
        await retract.mutateAsync(last.pairId);
      } catch {
        apply({ type: 'unlock' });
        return 'failed';
      }
      retractVerdict(last.pairId);
    }
    apply({ type: 'undo' });
    return 'done';
  }, [apply, retract, retractSkip, retractVerdict]);

  const toggleReason = useCallback(
    (reason: AffinityReason) => apply({ type: 'toggleReason', reason }),
    [apply],
  );
  const restart = useCallback(() => apply({ type: 'restart' }), [apply]);

  let status: DeckStatus = 'ready';
  if (isPending) status = 'loading';
  else if (!current && isError) status = 'error';
  else if (!current && hasNextPage) status = 'loading';
  else if (!current) status = 'done';

  return {
    status,
    current,
    next,
    index: state.index,
    loaded: pairs.length,
    hasMore: Boolean(hasNextPage),
    reasons: state.reasons,
    canUndo: state.history.length > 0,
    locked: state.locked,
    decide,
    undo,
    toggleReason,
    restart,
    refetch: () => void pairsQuery.refetch(),
  };
}
