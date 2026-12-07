import { motion } from '@/design';

export type SwipeDirection = 'right' | 'left';

/**
 * Decide qué hace un gesto al soltar. Puro y ejecutable en el hilo de UI (worklet):
 * supera el umbral de distancia (fracción del ancho) o la velocidad mínima.
 * Derecha = decisión positiva (¡Flechazo! / Me interesa); izquierda = negativa.
 */
export function resolveSwipe(
  translationX: number,
  velocityX: number,
  width: number,
): SwipeDirection | null {
  'worklet';
  const threshold = width * motion.swipe.thresholdRatio;
  if (translationX > threshold || velocityX > motion.swipe.velocityThreshold) return 'right';
  if (translationX < -threshold || velocityX < -motion.swipe.velocityThreshold) return 'left';
  return null;
}
