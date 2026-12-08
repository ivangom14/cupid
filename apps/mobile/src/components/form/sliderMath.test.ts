import {
  nearestThumb,
  positionFromValue,
  snapToStep,
  stepFrom,
  valueFromPosition,
  withThumbValue,
} from './sliderMath';

const distance = { min: 5, max: 300, step: 5 };
const age = { min: 18, max: 99, step: 1 };

describe('sliderMath', () => {
  it('snaps to the grid and clamps', () => {
    expect(snapToStep(52, distance)).toBe(50);
    expect(snapToStep(53, distance)).toBe(55);
    expect(snapToStep(1000, distance)).toBe(300);
    expect(snapToStep(-4, age)).toBe(18);
  });

  it('maps positions and values both ways', () => {
    expect(valueFromPosition(0, 200, age)).toBe(18);
    expect(valueFromPosition(200, 200, age)).toBe(99);
    expect(valueFromPosition(100, 200, distance)).toBe(155);
    expect(valueFromPosition(10, 0, age)).toBe(18);
    expect(positionFromValue(52, 295, distance)).toBeCloseTo(((52 - 5) / 295) * 295);
    expect(positionFromValue(5000, 100, distance)).toBe(100);
  });

  it('steps from off-grid values onto the grid only when moved', () => {
    expect(stepFrom(52, 1, distance)).toBe(55);
    expect(stepFrom(52, -1, distance)).toBe(50);
    expect(stepFrom(50, 1, distance)).toBe(55);
    expect(stepFrom(50, -1, distance)).toBe(45);
    expect(stepFrom(300, 1, distance)).toBe(300);
    expect(stepFrom(5, -1, distance)).toBe(5);
    expect(stepFrom(18, -1, age)).toBe(18);
  });

  it('picks the nearest thumb', () => {
    expect(nearestThumb(10, [20, 200])).toBe(0);
    expect(nearestThumb(150, [20, 200])).toBe(1);
    expect(nearestThumb(100, [100, 100])).toBe(0);
    expect(nearestThumb(120, [100, 100])).toBe(1);
  });

  it('never lets range thumbs cross', () => {
    expect(withThumbValue([25, 38], 0, 60)).toEqual([38, 38]);
    expect(withThumbValue([25, 38], 1, 10)).toEqual([25, 25]);
    expect(withThumbValue([25, 38], 0, 18)).toEqual([18, 38]);
  });
});
