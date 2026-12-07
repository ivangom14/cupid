import type { AffinityReason } from '@/domain';

import type { DeckAction } from './swipe';

export const MAX_HISTORY = 10;

export interface HistoryEntry {
  pairId: string;
  action: DeckAction;
  /** Índice del par decidido (al deshacer vuelve a ser el actual). */
  index: number;
  /** Motivos que tenía seleccionados, para restaurarlos al deshacer. */
  reasons: AffinityReason[];
}

export interface DeckState {
  index: number;
  history: HistoryEntry[];
  reasons: AffinityReason[];
  /** Bloqueo anti-duplicados mientras una decisión o un deshacer está en curso. */
  locked: boolean;
}

export type DeckEvent =
  | { type: 'lock' }
  | { type: 'unlock' }
  | { type: 'advance'; pairId: string; action: DeckAction }
  | { type: 'undo' }
  | { type: 'toggleReason'; reason: AffinityReason }
  | { type: 'restart' };

export const initialDeckState: DeckState = { index: 0, history: [], reasons: [], locked: false };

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
        reasons: state.reasons,
      };
      return {
        index: state.index + 1,
        history: [...state.history, entry].slice(-MAX_HISTORY),
        reasons: [],
        locked: false,
      };
    }
    case 'undo': {
      const last = state.history[state.history.length - 1];
      if (!last) return state.locked ? { ...state, locked: false } : state;
      return {
        index: last.index,
        history: state.history.slice(0, -1),
        reasons: last.reasons,
        locked: false,
      };
    }
    case 'toggleReason': {
      if (state.locked) return state;
      const has = state.reasons.includes(event.reason);
      return {
        ...state,
        reasons: has
          ? state.reasons.filter((r) => r !== event.reason)
          : [...state.reasons, event.reason],
      };
    }
    case 'restart':
      return initialDeckState;
  }
}
