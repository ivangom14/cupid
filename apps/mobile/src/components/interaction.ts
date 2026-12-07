import { Platform, type PressableStateCallbackType, type ViewStyle } from 'react-native';

import { colors } from '@/design';
import { PRESS_SCALE } from '@/lib/motion';

/** react-native-web añade `hovered` y `focused` al estado de Pressable. */
export type PressState = PressableStateCallbackType & { hovered?: boolean; focused?: boolean };

const focusRing = {
  outlineWidth: 3,
  outlineStyle: 'solid',
  outlineColor: colors.primary,
  outlineOffset: 2,
} as const satisfies ViewStyle;

/** Retroalimentación común: escala + opacidad al pulsar y anillo de foco visible en web. */
export function pressFeedback(state: PressState, scale: number = PRESS_SCALE): ViewStyle {
  return {
    transform: [{ scale: state.pressed ? scale : 1 }],
    opacity: state.pressed ? 0.92 : 1,
    ...(Platform.OS === 'web' && state.focused ? focusRing : null),
  };
}
