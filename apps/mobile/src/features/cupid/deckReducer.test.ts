import {
  canDecide,
  canUndo,
  deckReducer,
  initialDeckState,
  MAX_HISTORY,
  type DeckState,
} from './deckReducer';

const reduce = (events: Parameters<typeof deckReducer>[1][], from: DeckState = initialDeckState) =>
  events.reduce(deckReducer, from);

describe('deckReducer', () => {
  it('advance moves on, records history and clears the reasons', () => {
    const s = reduce([
      { type: 'toggleReason', reason: 'humor' },
      { type: 'advance', pairId: 'p1', action: 'fit' },
    ]);
    expect(s.index).toBe(1);
    expect(s.reasons).toEqual([]);
    expect(s.locked).toBe(false);
    expect(s.history).toEqual([{ pairId: 'p1', action: 'fit', index: 0, reasons: ['humor'] }]);
  });

  it('toggleReason adds and removes, and is ignored while locked', () => {
    let s = reduce([{ type: 'toggleReason', reason: 'values' }]);
    expect(s.reasons).toEqual(['values']);
    s = reduce([{ type: 'toggleReason', reason: 'values' }], s);
    expect(s.reasons).toEqual([]);
    s = reduce([{ type: 'lock' }, { type: 'toggleReason', reason: 'values' }]);
    expect(s.reasons).toEqual([]);
  });

  it('the lock prevents a second decision until it is released', () => {
    const locked = reduce([{ type: 'lock' }]);
    expect(canDecide(initialDeckState, true)).toBe(true);
    expect(canDecide(locked, true)).toBe(false);
    expect(canDecide(initialDeckState, false)).toBe(false);
    expect(reduce([{ type: 'unlock' }], locked).locked).toBe(false);
    expect(reduce([{ type: 'lock' }], locked)).toBe(locked);
  });

  it('undo restores the previous pair and its reasons', () => {
    const s = reduce([
      { type: 'toggleReason', reason: 'lifestyle' },
      { type: 'advance', pairId: 'p1', action: 'unsure' },
      { type: 'toggleReason', reason: 'humor' },
      { type: 'advance', pairId: 'p2', action: 'no_fit' },
      { type: 'undo' },
    ]);
    expect(s.index).toBe(1);
    expect(s.reasons).toEqual(['humor']);
    expect(s.history).toHaveLength(1);
    const back = reduce([{ type: 'undo' }], s);
    expect(back.index).toBe(0);
    expect(back.reasons).toEqual(['lifestyle']);
    expect(canUndo(back)).toBe(false);
  });

  it('undo of a skip returns to that pair', () => {
    const s = reduce([{ type: 'advance', pairId: 'p1', action: 'skip' }, { type: 'undo' }]);
    expect(s.index).toBe(0);
    expect(s.history).toEqual([]);
  });

  it('boundaries: undo with no history is a no-op and history is capped', () => {
    expect(reduce([{ type: 'undo' }])).toEqual(initialDeckState);
    let s = initialDeckState;
    for (let i = 0; i < MAX_HISTORY + 5; i++) {
      s = deckReducer(s, { type: 'advance', pairId: `p${i}`, action: 'fit' });
    }
    expect(s.history).toHaveLength(MAX_HISTORY);
    expect(s.history[0]?.pairId).toBe('p5');
    expect(s.index).toBe(MAX_HISTORY + 5);
  });

  it('restart returns to the initial state', () => {
    const s = reduce([{ type: 'advance', pairId: 'p1', action: 'fit' }, { type: 'restart' }]);
    expect(s).toEqual(initialDeckState);
  });
});
