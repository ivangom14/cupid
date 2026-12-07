import { computeCrop, FOCUS_TARGET, HEAD_FACE_RATIO } from './photoCrop';

const covers = (r: NonNullable<ReturnType<typeof computeCrop>>, cw: number, ch: number) =>
  r.left <= 1e-9 && r.top <= 1e-9 && r.left + r.width >= cw - 1e-9 && r.top + r.height >= ch - 1e-9;

describe('computeCrop', () => {
  it('returns null without valid dimensions', () => {
    expect(
      computeCrop({ imageWidth: 0, imageHeight: 100, containerWidth: 50, containerHeight: 50 }),
    ).toBeNull();
    expect(
      computeCrop({ imageWidth: 100, imageHeight: 100, containerWidth: 0, containerHeight: 50 }),
    ).toBeNull();
    expect(
      computeCrop({
        imageWidth: Number.NaN,
        imageHeight: 100,
        containerWidth: 50,
        containerHeight: 50,
      }),
    ).toBeNull();
  });

  it('crops a vertical photo in a wide container without distortion and no gaps', () => {
    const r = computeCrop({
      imageWidth: 960,
      imageHeight: 1280,
      containerWidth: 400,
      containerHeight: 200,
      focus: { x: 0.5, y: 0.3 },
    })!;
    expect(r.width / r.height).toBeCloseTo(960 / 1280, 6);
    expect(r.width).toBeCloseTo(400, 6);
    expect(covers(r, 400, 200)).toBe(true);
    // El foco queda en el objetivo vertical (0.38 del contenedor).
    expect(r.top + 0.3 * r.height).toBeCloseTo(FOCUS_TARGET.y * 200, 6);
  });

  it('crops a horizontal photo in a very tall and narrow container', () => {
    const r = computeCrop({
      imageWidth: 1280,
      imageHeight: 960,
      containerWidth: 150,
      containerHeight: 300,
      focus: { x: 0.4, y: 0.4 },
    })!;
    expect(r.width / r.height).toBeCloseTo(1280 / 960, 6);
    expect(r.height).toBeCloseTo(300, 6);
    expect(covers(r, 150, 300)).toBe(true);
    expect(r.left + 0.4 * r.width).toBeCloseTo(75, 6);
  });

  it('never leaves gaps when the focus is near an edge', () => {
    for (const focus of [
      { x: 0, y: 0 },
      { x: 1, y: 1 },
      { x: 0.02, y: 0.98 },
      { x: 0.99, y: 0.01 },
    ]) {
      for (const [cw, ch] of [
        [100, 400],
        [400, 100],
        [300, 300],
      ] as const) {
        const r = computeCrop({
          imageWidth: 1024,
          imageHeight: 1280,
          containerWidth: cw,
          containerHeight: ch,
          focus,
        })!;
        expect(covers(r, cw, ch)).toBe(true);
        expect(r.width / r.height).toBeCloseTo(1024 / 1280, 6);
      }
    }
  });

  it('centres on the photo when there is no focus', () => {
    const r = computeCrop({
      imageWidth: 1000,
      imageHeight: 1000,
      containerWidth: 100,
      containerHeight: 50,
    })!;
    expect(r.left).toBeCloseTo(0, 6);
    expect(r.top + 0.5 * r.height).toBeCloseTo(FOCUS_TARGET.y * 50, 6);
  });

  it('head mode zooms so the face fills about 55% of the width', () => {
    const r = computeCrop({
      imageWidth: 960,
      imageHeight: 1280,
      containerWidth: 56,
      containerHeight: 56,
      focus: { x: 0.5, y: 0.35 },
      faceSize: 0.3,
      mode: 'head',
    })!;
    expect((0.3 * r.width) / 56).toBeCloseTo(HEAD_FACE_RATIO, 6);
    expect(r.width / r.height).toBeCloseTo(960 / 1280, 6);
    expect(covers(r, 56, 56)).toBe(true);
    expect(r.left + 0.5 * r.width).toBeCloseTo(28, 6);
    expect(r.top + 0.35 * r.height).toBeCloseTo(28, 6);
  });

  it('head mode without faceSize falls back to the normal focus crop', () => {
    const base = {
      imageWidth: 960,
      imageHeight: 1280,
      containerWidth: 56,
      containerHeight: 56,
      focus: { x: 0.5, y: 0.35 },
    };
    const head = computeCrop({ ...base, mode: 'head' })!;
    expect(head.width).toBeCloseTo(56, 6);
    expect(covers(head, 56, 56)).toBe(true);
  });

  it('head mode never zooms less than cover nor beyond the maximum', () => {
    const big = computeCrop({
      imageWidth: 1000,
      imageHeight: 1000,
      containerWidth: 100,
      containerHeight: 100,
      faceSize: 0.9,
      mode: 'head',
    })!;
    expect(big.width).toBeCloseTo(100, 6);
    const tiny = computeCrop({
      imageWidth: 1000,
      imageHeight: 1000,
      containerWidth: 100,
      containerHeight: 100,
      faceSize: 0.01,
      mode: 'head',
    })!;
    expect(tiny.width).toBeCloseTo(300, 6);
  });
});
