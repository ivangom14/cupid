import { resolveSwipe } from './swipe';

describe('resolveSwipe', () => {
  it('decides by distance (28 % of the width)', () => {
    expect(resolveSwipe(100, 0, 300)).toBe('right');
    expect(resolveSwipe(-100, 0, 300)).toBe('left');
    expect(resolveSwipe(80, 0, 300)).toBeNull();
    expect(resolveSwipe(-80, 0, 300)).toBeNull();
  });

  it('decides by velocity even for a short drag', () => {
    expect(resolveSwipe(20, 1200, 300)).toBe('right');
    expect(resolveSwipe(-20, -1200, 300)).toBe('left');
    expect(resolveSwipe(20, 500, 300)).toBeNull();
  });
});
