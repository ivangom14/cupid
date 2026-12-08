/** Matemática pura de los deslizadores (probada aparte, sin React). */

export interface SliderScale {
  min: number;
  max: number;
  step: number;
}

export const clamp = (n: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, n));

/** Ajusta un valor a la rejilla `min + k·step` dentro de [min, max]. */
export function snapToStep(value: number, { min, max, step }: SliderScale): number {
  const k = Math.round((value - min) / step);
  return clamp(min + k * step, min, max);
}

/** Posición horizontal (0 … `usable`) → valor ajustado a la rejilla. */
export function valueFromPosition(x: number, usable: number, scale: SliderScale): number {
  if (usable <= 0) return scale.min;
  const ratio = clamp(x / usable, 0, 1);
  return snapToStep(scale.min + ratio * (scale.max - scale.min), scale);
}

/** Valor → posición horizontal (0 … `usable`). Los valores fuera de escala se acotan. */
export function positionFromValue(value: number, usable: number, { min, max }: SliderScale) {
  if (max <= min || usable <= 0) return 0;
  return ((clamp(value, min, max) - min) / (max - min)) * usable;
}

/**
 * Siguiente valor de la rejilla en la dirección dada. Si el valor guardado no está en la rejilla
 * (p. ej. 52 km con paso 5) el primer movimiento lo lleva a la rejilla (55 / 50): solo se redondea
 * cuando la persona mueve el control.
 */
export function stepFrom(value: number, direction: 1 | -1, scale: SliderScale): number {
  const { min, max, step } = scale;
  const offset = (value - min) / step;
  const k = direction === 1 ? Math.floor(offset + 1e-9) + 1 : Math.ceil(offset - 1e-9) - 1;
  return clamp(min + k * step, min, max);
}

/** Índice del control más cercano a `position` (en empate, el de abajo si se pulsa a su izquierda). */
export function nearestThumb(position: number, positions: readonly number[]): number {
  let best = 0;
  let bestDistance = Infinity;
  positions.forEach((p, index) => {
    const distance = Math.abs(p - position);
    if (distance < bestDistance || (distance === bestDistance && position > p)) {
      best = index;
      bestDistance = distance;
    }
  });
  return best;
}

/** Sustituye el valor de un control sin dejar que los de un rango se crucen. */
export function withThumbValue(values: readonly number[], index: number, next: number): number[] {
  const lower = index > 0 ? (values[index - 1] ?? next) : -Infinity;
  const upper = index < values.length - 1 ? (values[index + 1] ?? next) : Infinity;
  const result = [...values];
  result[index] = clamp(next, lower, upper);
  return result;
}
