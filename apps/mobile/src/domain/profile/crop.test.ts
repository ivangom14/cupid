import { defaultCrop, isValidCrop, validateCrop } from './crop';
import { validatePhoto } from './validation';

const ratio = (c: { width: number; height: number }, w: number, h: number) =>
  (c.width * w) / (c.height * h);

describe('defaultCrop', () => {
  it('is the full image for an already 4:5 photo', () => {
    const c = defaultCrop(800, 1000);
    expect(c).toEqual({ x: 0, y: 0, width: 1, height: 1 });
  });

  it('keeps the full height on landscape and square images, centred', () => {
    const square = defaultCrop(1000, 1000);
    expect(square.height).toBe(1);
    expect(square.width).toBeCloseTo(0.8);
    expect(square.x).toBeCloseTo(0.1);
    const landscape = defaultCrop(1600, 1000);
    expect(landscape.height).toBe(1);
    expect(landscape.width).toBeCloseTo(0.5);
    expect(landscape.x).toBeCloseTo(0.25);
  });

  it('keeps the full width on tall images, centred', () => {
    const tall = defaultCrop(800, 2000);
    expect(tall.width).toBe(1);
    expect(tall.height).toBeCloseTo(0.5);
    expect(tall.y).toBeCloseTo(0.25);
  });

  it('is always 4:5 in pixels and valid', () => {
    for (const [w, h] of [
      [1000, 1000],
      [4000, 3000],
      [3000, 4000],
      [320, 2000],
      [2000, 320],
      [801, 1000],
    ] as const) {
      const c = defaultCrop(w, h, { x: 0.3, y: 0.7 });
      expect(ratio(c, w, h)).toBeCloseTo(0.8, 6);
      expect(isValidCrop(c, w, h)).toBe(true);
    }
  });

  it('centres on the focus and clamps inside the image', () => {
    const c = defaultCrop(1000, 1000, { x: 0.5, y: 0.5 });
    expect(c.x).toBeCloseTo(0.1);
    const left = defaultCrop(1000, 1000, { x: 0, y: 0 });
    expect(left.x).toBe(0);
    const right = defaultCrop(1000, 1000, { x: 1, y: 1 });
    expect(right.x).toBeCloseTo(0.2);
    expect(right.x + right.width).toBeLessThanOrEqual(1 + 1e-9);
    const focused = defaultCrop(2000, 1000, { x: 0.7, y: 0.5 });
    expect(focused.x + focused.width / 2).toBeCloseTo(0.7);
    const tall = defaultCrop(1000, 2000, { x: 0.5, y: 0.9 });
    expect(tall.y + tall.height).toBeCloseTo(1);
    const top = defaultCrop(1000, 2000, { x: 0.5, y: 0.05 });
    expect(top.y).toBe(0);
  });
});

describe('isValidCrop', () => {
  const sq = { x: 0.1, y: 0, width: 0.8, height: 1 };
  it('accepts 4:5 rectangles inside the image', () => {
    expect(isValidCrop(sq, 1000, 1000)).toBe(true);
    expect(isValidCrop({ x: 0, y: 0, width: 1, height: 1 }, 800, 1000)).toBe(true);
    expect(isValidCrop({ x: 0, y: 0, width: 0.803, height: 1 }, 1000, 1000)).toBe(true);
    expect(isValidCrop({ ...sq, x: 0.2 + 5e-7 }, 1000, 1000)).toBe(true);
  });

  it('rejects out of range rectangles', () => {
    expect(isValidCrop({ ...sq, x: 0.3 }, 1000, 1000)).toBe(false);
    expect(isValidCrop({ ...sq, x: -0.1 }, 1000, 1000)).toBe(false);
    expect(isValidCrop({ ...sq, y: -0.1 }, 1000, 1000)).toBe(false);
    expect(isValidCrop({ ...sq, width: 0 }, 1000, 1000)).toBe(false);
    expect(isValidCrop({ ...sq, height: 0 }, 1000, 1000)).toBe(false);
    expect(isValidCrop({ x: 0, y: 0.6, width: 0.4, height: 0.5 }, 1000, 1000)).toBe(false);
    expect(isValidCrop({ ...sq, x: Number.NaN }, 1000, 1000)).toBe(false);
  });

  it('rejects the wrong aspect ratio, measured in image pixels', () => {
    expect(isValidCrop({ x: 0, y: 0, width: 1, height: 1 }, 1000, 1000)).toBe(false);
    expect(isValidCrop({ x: 0, y: 0, width: 0.81, height: 1 }, 1000, 1000)).toBe(false);
    expect(isValidCrop({ x: 0, y: 0, width: 1, height: 0.8 }, 800, 1000)).toBe(false);
    expect(isValidCrop(sq, 800, 1000)).toBe(false);
  });

  it('reports invalid_crop with the right path', () => {
    expect(validateCrop(sq, 1000, 1000)).toEqual([]);
    expect(validateCrop({ ...sq, x: 0.5 }, 1000, 1000)).toEqual([
      { field: 'photo.crop', code: 'invalid_crop' },
    ]);
    expect(validateCrop({ ...sq, x: 0.5 }, 1000, 1000, 'photos[2]')[0]?.field).toBe(
      'photos[2].crop',
    );
  });
});

describe('validatePhoto with crop', () => {
  const photo = { mimeType: 'image/jpeg', byteSize: 1000, width: 1000, height: 1000 };
  it('accepts no crop or a valid crop and flags a bad one', () => {
    expect(validatePhoto(photo)).toEqual([]);
    expect(validatePhoto({ ...photo, crop: null })).toEqual([]);
    expect(validatePhoto({ ...photo, crop: { x: 0.1, y: 0, width: 0.8, height: 1 } })).toEqual([]);
    expect(validatePhoto({ ...photo, crop: { x: 0, y: 0, width: 1, height: 1 } })).toEqual([
      { field: 'photo.crop', code: 'invalid_crop' },
    ]);
  });
});
