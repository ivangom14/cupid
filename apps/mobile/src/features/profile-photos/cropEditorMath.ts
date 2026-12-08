/**
 * Matemática pura del editor de encuadre (sin React). Convenciones:
 * - La imagen original mide `iw × ih` px; el marco, `fw × fh` px en pantalla (proporción 4:5).
 * - Estado: `scale` (px de pantalla por px de imagen, uniforme: nunca deforma) y `tx`/`ty`, la posición
 *   de la esquina superior izquierda de la imagen respecto a la del marco (≤ 0).
 * - Escala mínima = la que cubre el marco (sin huecos); máxima = `MAX_ZOOM` × la mínima.
 * - `PhotoCrop` = rectángulo visible en fracciones de la imagen original.
 * Las funciones llevan la directiva `worklet` para poder usarse en el hilo de la interfaz (Reanimated).
 */
import type { PhotoCrop } from '@/domain';
import { defaultCrop } from '@/domain/profile';

export const MAX_ZOOM = 4;
export const CROP_ASPECT = 4 / 5;

export interface Size {
  width: number;
  height: number;
}

export interface EditorState {
  scale: number;
  tx: number;
  ty: number;
}

export function clampNumber(value: number, min: number, max: number): number {
  'worklet';
  return Math.min(max, Math.max(min, value));
}

/** Mayor marco 4:5 que cabe en el área disponible. */
export function fitFrame(availableWidth: number, availableHeight: number): Size {
  const width = Math.max(1, Math.min(availableWidth, availableHeight * CROP_ASPECT));
  return { width, height: width / CROP_ASPECT };
}

/** Escala mínima: la imagen cubre todo el marco. */
export function minScale(image: Size, frame: Size): number {
  'worklet';
  return Math.max(frame.width / image.width, frame.height / image.height);
}

export function maxScale(image: Size, frame: Size): number {
  'worklet';
  return minScale(image, frame) * MAX_ZOOM;
}

export function clampScale(scale: number, image: Size, frame: Size): number {
  'worklet';
  return clampNumber(scale, minScale(image, frame), maxScale(image, frame));
}

/** Acota la traslación para que nunca queden áreas vacías dentro del marco. */
export function clampTranslation(
  tx: number,
  ty: number,
  scale: number,
  image: Size,
  frame: Size,
): { tx: number; ty: number } {
  'worklet';
  return {
    tx: clampNumber(tx, Math.min(0, frame.width - image.width * scale), 0),
    ty: clampNumber(ty, Math.min(0, frame.height - image.height * scale), 0),
  };
}

/** Cambia la escala manteniendo fijo el punto `(fx, fy)` del marco (pellizco o botones de zoom). */
export function zoomAround(
  state: EditorState,
  nextScale: number,
  fx: number,
  fy: number,
  image: Size,
  frame: Size,
): EditorState {
  'worklet';
  const scale = clampScale(nextScale, image, frame);
  const ratio = scale / state.scale;
  const moved = clampTranslation(
    fx - (fx - state.tx) * ratio,
    fy - (fy - state.ty) * ratio,
    scale,
    image,
    frame,
  );
  return { scale, tx: moved.tx, ty: moved.ty };
}

/** Zoom relativo: 1 = cubre el marco, `MAX_ZOOM` = máximo. */
export function zoomOf(state: EditorState, image: Size, frame: Size): number {
  return state.scale / minScale(image, frame);
}

/** Estado → rectángulo normalizado de la imagen original. */
export function stateToCrop(state: EditorState, image: Size, frame: Size): PhotoCrop {
  const w = image.width * state.scale;
  const h = image.height * state.scale;
  return { x: -state.tx / w, y: -state.ty / h, width: frame.width / w, height: frame.height / h };
}

/**
 * Rectángulo normalizado → estado. Inversa exacta de `stateToCrop`. No se acota la escala máxima
 * (para reproducir cualquier encuadre guardado); solo se corrigen errores de redondeo en los bordes.
 */
export function cropToState(crop: PhotoCrop, image: Size, frame: Size): EditorState {
  const scale = Math.max(frame.width / (crop.width * image.width), minScale(image, frame));
  const moved = clampTranslation(
    -crop.x * image.width * scale,
    -crop.y * image.height * scale,
    scale,
    image,
    frame,
  );
  return { scale, tx: moved.tx, ty: moved.ty };
}

/** Estado inicial: el `crop` guardado o, sin él, el encuadre por defecto (según `focus`). */
export function initialState(
  image: Size,
  frame: Size,
  crop?: PhotoCrop,
  focus?: { x: number; y: number },
): EditorState {
  return cropToState(crop ?? defaultCrop(image.width, image.height, focus), image, frame);
}
