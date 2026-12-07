import { canDecide, deckReducer, initialDeckState, type DeckState } from './deckReducer';

const reduce = (events: Parameters<typeof deckReducer>[1][], from: DeckState = initialDeckState) =>
  events.reduce(deckReducer, from);

describe('deckReducer', () => {
  it('advance moves on to the next pair and releases the lock', () => {
    const s = reduce([{ type: 'lock' }, { type: 'advance' }]);
    expect(s).toEqual({ index: 1, locked: false });
  });

  it('is final: no history, undo, reasons or skip in its state', () => {
    const s = reduce([{ type: 'advance' }]);
    expect(Object.keys(s).sort()).toEqual(['index', 'locked']);
  });

  it('the lock prevents a second decision until it is released', () => {
    const locked = reduce([{ type: 'lock' }]);
    expect(canDecide(initialDeckState, true)).toBe(true);
    expect(canDecide(locked, true)).toBe(false);
    expect(canDecide(initialDeckState, false)).toBe(false);
    expect(reduce([{ type: 'unlock' }], locked).locked).toBe(false);
    expect(reduce([{ type: 'lock' }], locked)).toBe(locked);
  });

  it('restart returns to the initial state', () => {
    const s = reduce([{ type: 'advance' }, { type: 'restart' }]);
    expect(s).toEqual(initialDeckState);
  });
});
