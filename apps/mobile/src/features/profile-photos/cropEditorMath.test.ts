import { defaultCrop, isValidCrop } from '@/domain/profile';

import {
  clampTranslation,
  cropToState,
  fitFrame,
  initialState,
  maxScale,
  minScale,
  MAX_ZOOM,
  stateToCrop,
  zoomAround,
  zoomOf,
  type Size,
} from './cropEditorMath';

const frame = fitFrame(240, 400); // 240 × 300 (4:5)
const images: [string, Size][] = [
  ['vertical', { width: 900, height: 1600 }],
  ['horizontal', { width: 2400, height: 1200 }],
  ['cuadrada', { width: 1000, height: 1000 }],
  ['4:5 exacta', { width: 800, height: 1000 }],
];

describe('fitFrame', () => {
  it('keeps 4:5 limited by width or by height', () => {
    expect(fitFrame(240, 400)).toEqual({ width: 240, height: 300 });
    const tall = fitFrame(400, 250);
    expect(tall.height).toBeCloseTo(250, 9);
    expect(tall.width / tall.height).toBeCloseTo(0.8, 9);
  });
});

describe.each(images)('editor math with a %s photo', (_name, image) => {
  const min = minScale(image, frame);

  it('minimum scale covers the frame without gaps', () => {
    expect(image.width * min).toBeGreaterThanOrEqual(frame.width - 1e-9);
    expect(image.height * min).toBeGreaterThanOrEqual(frame.height - 1e-9);
    // y toca el marco en al menos un eje
    const exact = Math.min(image.width * min - frame.width, image.height * min - frame.height);
    expect(exact).toBeCloseTo(0, 9);
  });

  it('zoom goes from 1 to 4 over the minimum', () => {
    expect(maxScale(image, frame) / min).toBeCloseTo(MAX_ZOOM, 9);
    const start = initialState(image, frame);
    const tooBig = zoomAround(start, min * 100, 0, 0, image, frame);
    expect(tooBig.scale).toBeCloseTo(maxScale(image, frame), 9);
    const tooSmall = zoomAround(tooBig, min / 100, 0, 0, image, frame);
    expect(tooSmall.scale).toBeCloseTo(min, 9);
    expect(zoomOf(tooBig, image, frame)).toBeCloseTo(MAX_ZOOM, 9);
  });

  it('clamps translation so the frame is always covered', () => {
    for (const z of [1, 1.7, 4]) {
      const scale = min * z;
      for (const [x, y] of [
        [999, 999],
        [-99999, -99999],
        [0, -99999],
        [-99999, 0],
      ] as const) {
        const { tx, ty } = clampTranslation(x, y, scale, image, frame);
        expect(tx).toBeLessThanOrEqual(0);
        expect(ty).toBeLessThanOrEqual(0);
        expect(tx + image.width * scale).toBeGreaterThanOrEqual(frame.width - 1e-9);
        expect(ty + image.height * scale).toBeGreaterThanOrEqual(frame.height - 1e-9);
      }
    }
  });

  it('zoom keeps the point under the focal fixed (when not clamped)', () => {
    const base = zoomAround(initialState(image, frame), min * 2, 120, 150, image, frame);
    const f = { x: 100, y: 130 };
    const before = { x: (f.x - base.tx) / base.scale, y: (f.y - base.ty) / base.scale };
    const next = zoomAround(base, base.scale * 1.2, f.x, f.y, image, frame);
    const after = { x: (f.x - next.tx) / next.scale, y: (f.y - next.ty) / next.scale };
    // El punto se conserva salvo que el acotado lo impida; en el centro de la imagen no lo impide.
    if (next.tx < 0 && next.ty < 0 && next.tx > frame.width - image.width * next.scale) {
      expect(after.x).toBeCloseTo(before.x, 6);
    }
    expect(next.scale).toBeGreaterThan(base.scale);
  });

  it('default crop round-trips exactly and is a valid 4:5 crop', () => {
    const crop = defaultCrop(image.width, image.height);
    const state = cropToState(crop, image, frame);
    expect(state.scale).toBeCloseTo(min, 9);
    const back = stateToCrop(state, image, frame);
    for (const k of ['x', 'y', 'width', 'height'] as const) {
      expect(Math.abs(back[k] - crop[k])).toBeLessThan(1e-6);
    }
    expect(isValidCrop(back, image.width, image.height)).toBe(true);
  });

  it.each([
    [0.3, 0.2, 0.6],
    [0.1, 0.1, 0.4],
    [0.7, 0.9, 0.5],
  ])('a saved crop (center %f,%f; size %f of max) round-trips', (cx, cy, k) => {
    const max = defaultCrop(image.width, image.height);
    const width = max.width * k;
    const height = max.height * k;
    const crop = {
      x: Math.min(1 - width, Math.max(0, cx - width / 2)),
      y: Math.min(1 - height, Math.max(0, cy - height / 2)),
      width,
      height,
    };
    expect(isValidCrop(crop, image.width, image.height)).toBe(true);
    const state = cropToState(crop, image, frame);
    expect(zoomOf(state, image, frame)).toBeCloseTo(1 / k, 6);
    const back = stateToCrop(state, image, frame);
    for (const key of ['x', 'y', 'width', 'height'] as const) {
      expect(Math.abs(back[key] - crop[key])).toBeLessThan(1e-6);
    }
    // Reproducible: reabrir con el crop devuelto da el mismo estado.
    const again = cropToState(back, image, frame);
    expect(again.scale).toBeCloseTo(state.scale, 6);
    expect(again.tx).toBeCloseTo(state.tx, 4);
    expect(again.ty).toBeCloseTo(state.ty, 4);
  });

  it('initialState honours the focus and keeps the same state for the same crop', () => {
    const focus = { x: 0.2, y: 0.3 };
    const a = initialState(image, frame, undefined, focus);
    const b = initialState(image, frame, defaultCrop(image.width, image.height, focus));
    expect(a).toEqual(b);
  });
});

describe('crop stays inside the image at any pan/zoom', () => {
  it('stateToCrop of a clamped state is inside [0,1]', () => {
    const image = { width: 1234, height: 987 };
    for (const z of [1, 2.5, 4]) {
      for (const [x, y] of [
        [0, 0],
        [-5000, -5000],
        [-37, -91],
      ] as const) {
        const scale = minScale(image, frame) * z;
        const { tx, ty } = clampTranslation(x, y, scale, image, frame);
        const c = stateToCrop({ scale, tx, ty }, image, frame);
        expect(c.x).toBeGreaterThanOrEqual(-1e-9);
        expect(c.y).toBeGreaterThanOrEqual(-1e-9);
        expect(c.x + c.width).toBeLessThanOrEqual(1 + 1e-9);
        expect(c.y + c.height).toBeLessThanOrEqual(1 + 1e-9);
        expect(
          isValidCrop(
            { ...c, x: Math.max(0, c.x), y: Math.max(0, c.y) },
            image.width,
            image.height,
          ),
        ).toBe(true);
      }
    }
  });
});
