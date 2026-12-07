import { useReducedMotion } from 'react-native-reanimated';

import { motion } from '@/design';

export { useReducedMotion };

/** Duración efectiva: 0 cuando el usuario pide reducir movimiento. */
export function useDuration(ms: number = motion.base): number {
  return useReducedMotion() ? 0 : ms;
}

/** Escala de pulsación compartida por botones, chips y tarjetas pulsables. */
export const PRESS_SCALE = 0.96;
