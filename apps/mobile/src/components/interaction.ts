import { Platform, type PressableStateCallbackType, type ViewStyle } from 'react-native';

import { colors } from '@/design';
import { PRESS_SCALE } from '@/lib/motion';

/** react-native-web añade `hovered` y `focused` al estado de Pressable (`focused` también al tocar). */
export type PressState = PressableStateCallbackType & { hovered?: boolean; focused?: boolean };

/** Anillo de foco de teclado (solo web). Úsalo con `useFocusVisible()` de `@/platform`. */
export const focusRing = {
  outlineWidth: 3,
  outlineStyle: 'solid',
  outlineColor: colors.primary,
  outlineOffset: 2,
} as const satisfies ViewStyle;

/**
 * Retroalimentación común: escala + opacidad al pulsar. El anillo de foco (web) solo aparece si
 * `focusVisible` es `true` (foco por teclado, ver `useFocusVisible`); al tocar o hacer clic nunca
 * hay contorno. Por omisión no hay anillo: cada control enfocable usa `useFocusVisible`.
 */
export function pressFeedback(
  state: PressState,
  scale: number = PRESS_SCALE,
  focusVisible = false,
): ViewStyle {
  return {
    transform: [{ scale: state.pressed ? scale : 1 }],
    // Solo al pulsar: un `opacity: 1` fijo anularía el estilo «desactivado» del componente.
    ...(state.pressed ? { opacity: 0.92 } : null),
    // Anillo solo con foco de teclado (`useFocusVisible`); nunca al tocar o hacer clic.
    ...(Platform.OS === 'web' && focusVisible ? focusRing : null),
  };
}
