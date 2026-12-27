import { Platform, Pressable, StyleSheet, Switch, View } from 'react-native';

import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import { haptic } from '@/lib/haptics';
import { useFocusVisible } from '@/platform';

import { AppText } from './AppText';
import { Icon, type IconName } from './Icon';
import { pressFeedback, type PressState } from './interaction';

interface Props {
  title: string;
  description?: string;
  value: boolean;
  onValueChange: (value: boolean) => void;
  icon?: IconName;
  disabled?: boolean;
  testID?: string;
}

/** Fila con interruptor. Toda la fila es el control accesible (rol «switch»). */
export function ToggleRow({
  title,
  description,
  value,
  onValueChange,
  icon,
  disabled,
  testID,
}: Props) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="switch"
      accessibilityLabel={title}
      accessibilityHint={description}
      aria-checked={value}
      aria-disabled={!!disabled}
      disabled={disabled}
      onPress={() => {
        haptic('selection');
        onValueChange(!value);
      }}
      testID={testID}
      {...focusProps}
      style={(state: PressState) => [
        styles.row,
        disabled && styles.disabled,
        pressFeedback(state, 0.985, focusVisible),
      ]}
    >
      {icon ? (
        <View style={styles.icon}>
          <Icon name={icon} size={20} color={colors.primaryInk} />
        </View>
      ) : null}
      <View style={styles.text}>
        <AppText variant="bodyStrong">{title}</AppText>
        {description ? (
          <AppText variant="caption" tone="muted">
            {description}
          </AppText>
        ) : null}
      </View>
      <Switch
        value={value}
        disabled={disabled}
        onValueChange={onValueChange}
        trackColor={{ true: colors.primary, false: colors.border }}
        thumbColor={colors.surface}
        // react-native-web pinta el pulgar activo en verde azulado por defecto; lo alineamos con la marca.
        {...(Platform.OS === 'web' ? ({ activeThumbColor: colors.surface } as object) : {})}
        accessible={false}
        importantForAccessibility="no-hide-descendants"
        pointerEvents="none"
      />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    minHeight: MIN_TOUCH + 12,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.md,
  },
  disabled: { opacity: 0.5 },
  icon: {
    width: 36,
    height: 36,
    borderRadius: radii.pill,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  text: { flex: 1, gap: 2 },
});
