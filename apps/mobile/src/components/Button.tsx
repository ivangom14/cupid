import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  View,
  type StyleProp,
  type ViewStyle,
} from 'react-native';

import { colors, MIN_TOUCH, radii, spacing } from '@/design';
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
  secondary: { bg: colors.surface, pressed: colors.primarySoft, fg: colors.primary },
  soft: { bg: colors.primarySoft, pressed: colors.primaryLine, fg: colors.primary },
  ghost: { bg: 'transparent', pressed: colors.primarySoft, fg: colors.primary },
  /** Acciones destructivas e irreversibles (p. ej. eliminar la cuenta). */
  danger: { bg: colors.dangerStrong, pressed: colors.dangerStrongPressed, fg: colors.onPrimary },
} as const;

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
        variant === 'secondary' && styles.outlined,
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
  outlined: { borderWidth: 1.5, borderColor: colors.primary },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  label: { fontSize: 15, lineHeight: 20, textAlign: 'center' },
  disabled: { opacity: 0.45 },
});
