import { defaultCrop } from '@/domain/profile';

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

describe('computeCrop with a saved crop', () => {
  const photos = [
    { name: 'vertical', w: 900, h: 1600 },
    { name: 'horizontal', w: 2400, h: 1200 },
    { name: 'cuadrada', w: 1000, h: 1000 },
  ];

  it.each(photos)('shows exactly the saved rectangle in a 4:5 container ($name)', ({ w, h }) => {
    const base = defaultCrop(w, h);
    const crop = {
      x: 0.2 * (1 - base.width * 0.5),
      y: 0.1 * (1 - base.height * 0.5),
      width: base.width * 0.5,
      height: base.height * 0.5,
    };
    const cw = 200;
    const ch = 250;
    const r = computeCrop({
      imageWidth: w,
      imageHeight: h,
      containerWidth: cw,
      containerHeight: ch,
      crop,
      focus: { x: 0.9, y: 0.9 }, // el crop manda sobre el foco
    })!;
    // El contenedor muestra [x, x+width] × [y, y+height] de la imagen.
    expect(-r.left / r.width).toBeCloseTo(crop.x, 6);
    expect(-r.top / r.height).toBeCloseTo(crop.y, 6);
    expect(cw / r.width).toBeCloseTo(crop.width, 6);
    expect(ch / r.height).toBeCloseTo(crop.height, 6);
    expect(r.width / r.height).toBeCloseTo(w / h, 6); // sin deformar
  });

  it('uses the center and size of the crop in a square container, with no gaps', () => {
    const w = 1000;
    const h = 1000;
    const crop = { x: 0.1, y: 0.2, width: 0.4, height: 0.5 };
    const r = computeCrop({
      imageWidth: w,
      imageHeight: h,
      containerWidth: 100,
      containerHeight: 100,
      crop,
      mode: 'head',
    })!;
    expect(covers(r, 100, 100)).toBe(true);
    expect(r.width / r.height).toBeCloseTo(1, 6);
    // El rectángulo cubre el contenedor: escala = max(cw / (w·iw), ch / (h·ih)) = 100 / 400.
    expect(r.width).toBeCloseTo(1000 * 0.25, 6);
    // Centro del rectángulo (0.3, 0.45) queda en el centro, salvo acotado.
    expect(r.left + 0.3 * r.width).toBeCloseTo(50, 6);
    expect(r.top + 0.45 * r.height).toBeCloseTo(50, 6);
  });

  it('never leaves gaps when the crop touches an edge, and ignores invalid crops', () => {
    const r = computeCrop({
      imageWidth: 800,
      imageHeight: 1000,
      containerWidth: 60,
      containerHeight: 60,
      crop: { x: 0, y: 0, width: 0.2, height: 0.16 },
    })!;
    expect(covers(r, 60, 60)).toBe(true);
    const fallback = computeCrop({
      imageWidth: 800,
      imageHeight: 1000,
      containerWidth: 80,
      containerHeight: 100,
      crop: { x: 0, y: 0, width: 0, height: 0 },
    })!;
    expect(fallback.width).toBeCloseTo(80, 6);
    expect(
      computeCrop({
        imageWidth: 800,
        imageHeight: 1000,
        containerWidth: 80,
        containerHeight: 100,
        crop: null,
      }),
    ).toEqual(fallback);
  });
});
