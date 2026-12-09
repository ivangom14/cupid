import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Icon } from '@/components';
import { pressFeedback, type PressState } from '@/components/interaction';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import { useFocusVisible } from '@/platform';

interface Props {
  label: string;
  description?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
  testID?: string;
}

/** Casilla accesible (rol «checkbox», `aria-checked`) con su texto. Toda la fila es el control. */
export function CheckRow({ label, description, checked, onChange, disabled, testID }: Props) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="checkbox"
      accessibilityLabel={label}
      accessibilityHint={description}
      aria-checked={checked}
      aria-disabled={!!disabled}
      disabled={disabled}
      onPress={() => onChange(!checked)}
      testID={testID}
      {...focusProps}
      style={(state: PressState) => [styles.row, pressFeedback(state, 0.99, focusVisible)]}
    >
      <View style={[styles.box, checked && styles.boxChecked]}>
        {checked ? <Icon name="checkmark" size={16} color={colors.onPrimary} /> : null}
      </View>
      <View style={styles.text}>
        <AppText variant="body">{label}</AppText>
        {description ? (
          <AppText variant="caption" tone="muted">
            {description}
          </AppText>
        ) : null}
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    minHeight: MIN_TOUCH,
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.md,
    paddingVertical: spacing.xs,
  },
  box: {
    width: 24,
    height: 24,
    marginTop: spacing.xxs,
    borderRadius: radii.xs,
    borderWidth: 2,
    borderColor: colors.inkMuted,
    backgroundColor: colors.surface,
    alignItems: 'center',
    justifyContent: 'center',
  },
  boxChecked: { backgroundColor: colors.primary, borderColor: colors.primary },
  text: { flex: 1, gap: spacing.xxs },
});
