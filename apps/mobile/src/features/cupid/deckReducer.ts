import type { EvaluationVerdict } from '@/domain';

/** Decisión binaria de Cupido: derecha = ¡Flechazo! (`fit`), izquierda = No encajan (`no_fit`). */
export type DeckAction = EvaluationVerdict;

export interface DeckState {
  index: number;
  /** Bloqueo anti-duplicados mientras una decisión está en curso. */
  locked: boolean;
}

export type DeckEvent =
  { type: 'lock' } | { type: 'unlock' } | { type: 'advance' } | { type: 'restart' };

export const initialDeckState: DeckState = { index: 0, locked: false };

/** Se puede decidir solo si hay un par actual y no hay otra decisión en curso. */
export const canDecide = (state: DeckState, hasCurrent: boolean): boolean =>
  hasCurrent && !state.locked;

export function deckReducer(state: DeckState, event: DeckEvent): DeckState {
  switch (event.type) {
    case 'lock':
      return state.locked ? state : { ...state, locked: true };
    case 'unlock':
      return state.locked ? { ...state, locked: false } : state;
    case 'advance':
      return { index: state.index + 1, locked: false };
    case 'restart':
      return initialDeckState;
  }
}
