import { motion } from '@/design';
import type { EvaluationVerdict } from '@/domain';

export type DeckAction = EvaluationVerdict | 'skip';

/**
 * Decide qué hace un gesto al soltar. Puro y ejecutable en el hilo de UI (worklet):
 * supera el umbral de distancia (fracción del ancho) o la velocidad mínima.
 */
export function resolveSwipe(
  translationX: number,
  velocityX: number,
  width: number,
): 'fit' | 'no_fit' | null {
  'worklet';
  const threshold = width * motion.swipe.thresholdRatio;
  if (translationX > threshold || velocityX > motion.swipe.velocityThreshold) return 'fit';
  if (translationX < -threshold || velocityX < -motion.swipe.velocityThreshold) return 'no_fit';
  return null;
}
