import { PROFILE_LIMITS as LIMITS } from './catalog';
import type { FieldError, PhotoCrop } from './types';

// Mismas reglas que `validate_crop` de la API (apps/api/.../domain/rules.py).
const EPSILON = 1e-6;
const ASPECT_TOLERANCE = 0.01;

/** Punto de interés normalizado (0–1). */
export interface CropFocus {
  x: number;
  y: number;
}

const clamp = (value: number, min: number, max: number) => Math.min(Math.max(value, min), max);

/**
 * Rectángulo 4:5 (en píxeles) normalizado más grande posible dentro de la imagen, centrado en
 * `focus` (centro de la imagen por omisión) y acotado para no salirse de ella.
 */
export function defaultCrop(width: number, height: number, focus?: CropFocus): PhotoCrop {
  const aspect = LIMITS.photoAspect;
  const fullHeight = width / height >= aspect;
  const w = fullHeight ? (aspect * height) / width : 1;
  const h = fullHeight ? 1 : width / aspect / height;
  const cx = focus?.x ?? 0.5;
  const cy = focus?.y ?? 0.5;
  return {
    x: clamp(cx - w / 2, 0, 1 - w),
    y: clamp(cy - h / 2, 0, 1 - h),
    width: w,
    height: h,
  };
}

/** Dentro de la imagen y con proporción 4:5 ±1 % medida en píxeles de la imagen original. */
export function isValidCrop(crop: PhotoCrop, width: number, height: number): boolean {
  const finite = [crop.x, crop.y, crop.width, crop.height].every(Number.isFinite);
  const inside =
    finite &&
    crop.x >= -EPSILON &&
    crop.y >= -EPSILON &&
    crop.width > 0 &&
    crop.height > 0 &&
    crop.x + crop.width <= 1 + EPSILON &&
    crop.y + crop.height <= 1 + EPSILON;
  if (!inside || !(width > 0) || !(height > 0)) return false;
  const ratio = (crop.width * width) / (crop.height * height);
  return Math.abs(ratio - LIMITS.photoAspect) <= LIMITS.photoAspect * ASPECT_TOLERANCE;
}

export function validateCrop(
  crop: PhotoCrop,
  width: number,
  height: number,
  prefix = 'photo',
): FieldError[] {
  return isValidCrop(crop, width, height)
    ? []
    : [{ field: `${prefix}.crop`, code: 'invalid_crop' }];
}
