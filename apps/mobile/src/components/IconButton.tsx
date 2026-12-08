import type { ReactNode } from 'react';
import { Pressable, StyleSheet, type StyleProp, type ViewStyle } from 'react-native';

import { colors, MIN_TOUCH, palette, radii, verdictColors } from '@/design';
import { useFocusVisible } from '@/platform';

import { Icon, type IconName } from './Icon';
import { pressFeedback, type PressState } from './interaction';

export type IconButtonTone = 'fit' | 'no_fit' | 'neutral' | 'primary';

interface Props {
  /** Icono del catálogo. Se ignora si hay `children`. */
  icon?: IconName;
  /** Contenido propio (p. ej. un SVG como `FlechazoMark`) en lugar de `icon`. */
  children?: ReactNode;
  /** Etiqueta accesible (obligatoria: el botón no tiene texto visible). */
  label: string;
  onPress: () => void;
  tone?: IconButtonTone;
  size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl';
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
  testID?: string;
}

const tones: Record<IconButtonTone, { bg: string; fg: string; border?: string }> = {
  fit: { bg: verdictColors.fit.solid, fg: colors.ink },
  no_fit: { bg: colors.surface, fg: palette.ink600, border: colors.border },
  neutral: { bg: colors.surface, fg: colors.ink, border: colors.border },
  primary: { bg: colors.primary, fg: colors.onPrimary },
};

/** `xs`: botón compacto sobre una foto (32 px visibles; `hitSlop` completa los 44 px táctiles en nativo). */
const sizes = { xs: 32, sm: MIN_TOUCH, md: 52, lg: 64, xl: 76 } as const;
const iconSizes = { xs: 18, sm: 20, md: 24, lg: 28, xl: 34 } as const;

export function IconButton({
  icon,
  children,
  label,
  onPress,
  tone = 'neutral',
  size = 'md',
  disabled,
  style,
  testID,
}: Props) {
  const t = tones[tone];
  const dim = sizes[size];
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      aria-disabled={!!disabled}
      disabled={disabled}
      onPress={onPress}
      testID={testID}
      {...focusProps}
      hitSlop={size === 'xs' ? (MIN_TOUCH - sizes.xs) / 2 : size === 'sm' ? 4 : 0}
      style={(state: PressState) => [
        styles.base,
        { width: dim, height: dim, borderRadius: radii.pill, backgroundColor: t.bg },
        t.border ? { borderWidth: 1.5, borderColor: t.border } : null,
        disabled && styles.disabled,
        pressFeedback(state, 0.9, focusVisible),
        style,
      ]}
    >
      {children ?? (icon ? <Icon name={icon} size={iconSizes[size]} color={t.fg} /> : null)}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: { alignItems: 'center', justifyContent: 'center' },
  disabled: { opacity: 0.4 },
});
