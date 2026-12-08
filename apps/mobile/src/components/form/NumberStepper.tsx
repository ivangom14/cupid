import { Pressable, StyleSheet, View, type AccessibilityActionEvent } from 'react-native';

import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import { haptic } from '@/lib/haptics';
import { useFocusVisible } from '@/platform';

import { AppText } from '../AppText';
import { FieldErrorText } from './FieldErrorText';
import { pressFeedback, type PressState } from '../interaction';

interface Props {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min: number;
  max: number;
  step?: number;
  /** Texto tras el valor (p. ej. «años»). */
  unit?: string;
  error?: string | null;
  testID?: string;
}

function StepButton({
  symbol,
  label,
  disabled,
  onPress,
  testID,
}: {
  symbol: string;
  label: string;
  disabled: boolean;
  onPress: () => void;
  testID?: string;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      aria-disabled={disabled}
      disabled={disabled}
      onPress={onPress}
      testID={testID}
      {...focusProps}
      style={(state: PressState) => [
        styles.button,
        disabled && styles.disabled,
        pressFeedback(state, 0.92, focusVisible),
      ]}
    >
      <AppText variant="title" tone="primary">
        {symbol}
      </AppText>
    </Pressable>
  );
}

export function NumberStepper({
  label,
  value,
  onChange,
  min,
  max,
  step = 1,
  unit,
  error,
  testID,
}: Props) {
  const clamp = (n: number) => Math.min(max, Math.max(min, n));
  const change = (delta: number) => {
    haptic('selection');
    onChange(clamp(value + delta));
  };
  const onAction = (event: AccessibilityActionEvent) => {
    if (event.nativeEvent.actionName === 'increment') change(step);
    if (event.nativeEvent.actionName === 'decrement') change(-step);
  };
  return (
    <View style={styles.wrap}>
      <View
        style={styles.row}
        accessible
        accessibilityRole="adjustable"
        accessibilityLabel={label}
        accessibilityValue={{ min, max, now: value, text: unit ? `${value} ${unit}` : `${value}` }}
        accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
        onAccessibilityAction={onAction}
      >
        <AppText variant="label" style={styles.label}>
          {label}
        </AppText>
        <View style={styles.controls}>
          <StepButton
            symbol="−"
            label={`Reducir ${label.toLowerCase()}`}
            disabled={value <= min}
            onPress={() => change(-step)}
            testID={testID ? `${testID}-minus` : undefined}
          />
          <AppText
            variant="title"
            style={styles.value}
            testID={testID ? `${testID}-value` : undefined}
          >
            {unit ? `${value} ${unit}` : String(value)}
          </AppText>
          <StepButton
            symbol="+"
            label={`Aumentar ${label.toLowerCase()}`}
            disabled={value >= max}
            onPress={() => change(step)}
            testID={testID ? `${testID}-plus` : undefined}
          />
        </View>
      </View>
      <FieldErrorText message={error} testID={testID ? `${testID}-error` : undefined} />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs + 2 },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  label: { flex: 1 },
  controls: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  value: { minWidth: spacing.huge + spacing.xxl, textAlign: 'center' },
  button: {
    width: MIN_TOUCH,
    height: MIN_TOUCH,
    borderRadius: radii.pill,
    backgroundColor: colors.surface,
    borderWidth: 1.5,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  disabled: { opacity: 0.4 },
});
