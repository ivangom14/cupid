import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  View,
  type StyleProp,
  type ViewStyle,
} from 'react-native';

import { colors, MIN_TOUCH, radii, shadows, spacing, strokes } from '@/design';
import { useFocusVisible } from '@/platform';

import { AppText } from './AppText';
import { Icon, type IconName } from './Icon';
import { pressFeedback, type PressState } from './interaction';

export type ButtonVariant = 'primary' | 'accent' | 'secondary' | 'soft' | 'ghost' | 'danger';

interface Props {
  label: string;
  onPress: () => void;
  variant?: ButtonVariant;
  size?: 'md' | 'lg';
  icon?: IconName;
  disabled?: boolean;
  loading?: boolean;
  accessibilityLabel?: string;
  accessibilityHint?: string;
  style?: StyleProp<ViewStyle>;
  testID?: string;
}

const variants = {
  primary: { bg: colors.primary, pressed: colors.primaryPressed, fg: colors.onPrimary },
  accent: { bg: colors.accent, pressed: colors.accentPressed, fg: colors.ink },
  secondary: { bg: colors.surface, pressed: colors.backgroundAlt, fg: colors.ink },
  soft: { bg: colors.primarySoft, pressed: colors.primaryLine, fg: colors.onAccentSoft },
  ghost: { bg: 'transparent', pressed: colors.backgroundAlt, fg: colors.ink },
  /** Acciones destructivas e irreversibles (p. ej. eliminar la cuenta). */
  danger: { bg: colors.dangerStrong, pressed: colors.dangerStrongPressed, fg: colors.onStrong },
} as const;

const STICKER = new Set<ButtonVariant>(['primary', 'accent', 'secondary']);

export function Button({
  label,
  onPress,
  variant = 'primary',
  size = 'md',
  icon,
  disabled,
  loading,
  accessibilityLabel,
  accessibilityHint,
  style,
  testID,
}: Props) {
  const v = variants[variant];
  const inactive = !!disabled || !!loading;
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel ?? label}
      accessibilityHint={accessibilityHint}
      aria-disabled={!!disabled}
      aria-busy={!!loading}
      disabled={inactive}
      onPress={onPress}
      testID={testID}
      {...focusProps}
      style={(state: PressState) => [
        styles.base,
        size === 'lg' && styles.large,
        { backgroundColor: state.pressed ? v.pressed : v.bg },
        // Verbena: los botones con relleno son «pegatinas» (borde de tinta + sombra sólida que se
        // aplasta al pulsar).
        STICKER.has(variant) && (state.pressed ? styles.stickerPressed : styles.sticker),
        disabled && styles.disabled,
        pressFeedback(state, undefined, focusVisible),
        style,
      ]}
    >
      <View style={styles.row}>
        {loading ? (
          <ActivityIndicator size="small" color={v.fg} />
        ) : icon ? (
          <Icon name={icon} size={size === 'lg' ? 22 : 20} color={v.fg} />
        ) : null}
        <AppText variant="label" style={[styles.label, { color: v.fg }]}>
          {label}
        </AppText>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    minHeight: MIN_TOUCH + 4,
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.sm,
    borderRadius: radii.pill,
    alignItems: 'center',
    justifyContent: 'center',
  },
  large: { minHeight: 56, paddingHorizontal: spacing.xxl },
  sticker: {
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    marginBottom: 4,
    ...shadows.sticker,
  },
  stickerPressed: {
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    marginBottom: 4,
    ...shadows.stickerPressed,
  },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  label: { fontSize: 16, lineHeight: 20, textAlign: 'center', fontWeight: '800' },
  disabled: { opacity: 0.45 },
});
