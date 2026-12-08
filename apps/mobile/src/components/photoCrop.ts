/** Recorte por punto de interés o por encuadre guardado: funciones puras, sin React Native. */

import type { PhotoCrop } from '@/domain';

export interface CropInput {
  /** Dimensiones originales de la foto (px). */
  imageWidth: number;
  imageHeight: number;
  /** Medidas del contenedor (px). */
  containerWidth: number;
  containerHeight: number;
  /** Centro de la cara (0–1). Sin él, el centro de la foto. */
  focus?: { x: number; y: number };
  /** Ancho de la cara / ancho de la foto (0–1). */
  faceSize?: number;
  /**
   * Encuadre guardado (rectángulo normalizado 4:5 de la imagen original). Si está, manda sobre `focus`:
   * en un contenedor 4:5 se muestra exactamente ese rectángulo; en otras proporciones se usa su centro
   * como foco y su tamaño como zoom (sin huecos ni deformación). La imagen original no se modifica.
   */
  crop?: PhotoCrop | null;
  /** `head`: miniaturas y avatares, amplía hasta que la cara ocupe `HEAD_FACE_RATIO` del ancho. */
  mode?: 'cover' | 'head';
}

/** Rectángulo de la imagen escalada, relativo al contenedor (`left`/`top` ≤ 0 al recortar). */
export interface CropRect {
  width: number;
  height: number;
  left: number;
  top: number;
}

/** Posición objetivo del foco dentro del contenedor (cara en el tercio superior-medio). */
export const FOCUS_TARGET = { x: 0.5, y: 0.38 } as const;
/** Fracción del ancho del contenedor que debe ocupar la cara en el modo `head`. */
export const HEAD_FACE_RATIO = 0.55;
/** Ampliación máxima sobre el «cover» en modo `head`, para no pixelar ni perder el contexto. */
export const HEAD_MAX_ZOOM = 3;

const clamp = (v: number, min: number, max: number) => Math.min(max, Math.max(min, v));
const unit = (v: number) => clamp(Number.isFinite(v) ? v : 0.5, 0, 1);

/**
 * Calcula el rectángulo «cover» con escala UNIFORME (nunca deforma) desplazado para que el foco
 * quede en la posición objetivo, acotado para no dejar huecos. Devuelve `null` si faltan
 * dimensiones válidas (el llamador cae a `resizeMode="cover"` centrado).
 */
export function computeCrop(input: CropInput): CropRect | null {
  const { imageWidth: iw, imageHeight: ih, containerWidth: cw, containerHeight: ch } = input;
  if (![iw, ih, cw, ch].every((n) => Number.isFinite(n) && n > 0)) return null;

  const saved = input.crop;
  if (saved && [saved.x, saved.y, saved.width, saved.height].every(Number.isFinite)) {
    if (saved.width > 0 && saved.height > 0) {
      // Escala uniforme que cubre el contenedor con el rectángulo guardado; centrado en él.
      const s = Math.max(cw / (saved.width * iw), ch / (saved.height * ih));
      const w = iw * s;
      const h = ih * s;
      return {
        width: w,
        height: h,
        left: clamp(cw / 2 - (saved.x + saved.width / 2) * w, Math.min(0, cw - w), 0),
        top: clamp(ch / 2 - (saved.y + saved.height / 2) * h, Math.min(0, ch - h), 0),
      };
    }
  }

  const cover = Math.max(cw / iw, ch / ih);
  let scale = cover;
  const head = input.mode === 'head';
  const hasFace = input.faceSize != null && input.faceSize > 0 && input.faceSize <= 1;
  if (head && hasFace) {
    const wanted = (HEAD_FACE_RATIO * cw) / ((input.faceSize as number) * iw);
    scale = clamp(wanted, cover, cover * HEAD_MAX_ZOOM);
  }
  const width = iw * scale;
  const height = ih * scale;

  const fx = unit(input.focus?.x ?? 0.5);
  const fy = unit(input.focus?.y ?? 0.5);
  // En miniaturas la cara va centrada; en tarjetas, en el tercio superior-medio.
  const target = head ? { x: 0.5, y: 0.5 } : FOCUS_TARGET;
  const left = clamp(target.x * cw - fx * width, cw - width, 0);
  const top = clamp(target.y * ch - fy * height, ch - height, 0);
  return { width, height, left, top };
}
