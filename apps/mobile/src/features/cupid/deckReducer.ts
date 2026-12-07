import type { EvaluationVerdict } from '@/domain';

/** Decisión binaria de Cupido: derecha = ¡Flechazo! (`fit`), izquierda = No encajan (`no_fit`). */
export type DeckAction = EvaluationVerdict;

export const MAX_HISTORY = 10;

export interface HistoryEntry {
  pairId: string;
  action: DeckAction;
  /** Índice del par decidido (al deshacer vuelve a ser el actual). */
  index: number;
}

export interface DeckState {
  index: number;
  history: HistoryEntry[];
  /** Bloqueo anti-duplicados mientras una decisión o un deshacer está en curso. */
  locked: boolean;
}

export type DeckEvent =
  | { type: 'lock' }
  | { type: 'unlock' }
  | { type: 'advance'; pairId: string; action: DeckAction }
  | { type: 'undo' }
  | { type: 'restart' };

export const initialDeckState: DeckState = { index: 0, history: [], locked: false };

/** Se puede decidir solo si hay un par actual y no hay otra operación en curso. */
export const canDecide = (state: DeckState, hasCurrent: boolean): boolean =>
  hasCurrent && !state.locked;

export const canUndo = (state: DeckState): boolean => state.history.length > 0 && !state.locked;

export function deckReducer(state: DeckState, event: DeckEvent): DeckState {
  switch (event.type) {
    case 'lock':
      return state.locked ? state : { ...state, locked: true };
    case 'unlock':
      return state.locked ? { ...state, locked: false } : state;
    case 'advance': {
      const entry: HistoryEntry = {
        pairId: event.pairId,
        action: event.action,
        index: state.index,
      };
      return {
        index: state.index + 1,
        history: [...state.history, entry].slice(-MAX_HISTORY),
        locked: false,
      };
    }
    case 'undo': {
      const last = state.history[state.history.length - 1];
      if (!last) return state.locked ? { ...state, locked: false } : state;
      return { index: last.index, history: state.history.slice(0, -1), locked: false };
    }
    case 'restart':
      return initialDeckState;
  }
}
