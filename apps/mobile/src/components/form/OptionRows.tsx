import { Pressable, StyleSheet, View } from 'react-native';

import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import { haptic } from '@/lib/haptics';
import { useFocusVisible } from '@/platform';

import { AppText } from '../AppText';
import { Icon } from '../Icon';
import { pressFeedback, type PressState } from '../interaction';

export interface OptionRow {
  id: string;
  label: string;
  description?: string;
}

interface Props {
  options: readonly OptionRow[];
  /** `radio`: una sola opción; `checkbox`: varias. La lógica de selección la decide el llamador. */
  mode: 'radio' | 'checkbox';
  selected: readonly string[];
  /** Se llama con el id pulsado (también al volver a pulsar una opción ya elegida). */
  onPress: (id: string) => void;
  accessibilityLabel: string;
  /** Filas `${testIDPrefix}-${id}`. */
  testIDPrefix?: string;
}

const INDICATOR = 22;

function Row({
  option,
  mode,
  checked,
  last,
  onPress,
  testID,
}: {
  option: OptionRow;
  mode: 'radio' | 'checkbox';
  checked: boolean;
  last: boolean;
  onPress: () => void;
  testID?: string;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole={mode}
      accessibilityLabel={option.label}
      accessibilityHint={option.description}
      aria-checked={checked}
      onPress={() => {
        haptic('selection');
        onPress();
      }}
      testID={testID}
      {...focusProps}
      style={(state: PressState) => [
        styles.row,
        !last && styles.divider,
        pressFeedback(state, 0.99, focusVisible),
      ]}
    >
      <View
        style={[
          styles.indicator,
          mode === 'radio' ? styles.round : styles.square,
          checked && styles.indicatorOn,
        ]}
      >
        {checked ? (
          mode === 'radio' ? (
            <View style={styles.dot} />
          ) : (
            <Icon name="checkmark" size={16} color={colors.onPrimary} />
          )
        ) : null}
      </View>
      <View style={styles.text}>
        <AppText variant="bodyStrong">{option.label}</AppText>
        {option.description ? (
          <AppText variant="caption" tone="muted">
            {option.description}
          </AppText>
        ) : null}
      </View>
    </Pressable>
  );
}

/**
 * Filas compactas con indicador de radio o casilla (sin cajas sueltas: un único contenedor con
 * líneas finas). Se usa para «Tu género» (radio) y «¿A quién te gustaría conocer?» (casillas).
 */
export function OptionRows({
  options,
  mode,
  selected,
  onPress,
  accessibilityLabel,
  testIDPrefix,
}: Props) {
  return (
    <View
      style={styles.group}
      accessibilityRole={mode === 'radio' ? 'radiogroup' : 'none'}
      accessibilityLabel={accessibilityLabel}
    >
      {options.map((option, index) => (
        <Row
          key={option.id}
          option={option}
          mode={mode}
          checked={selected.includes(option.id)}
          last={index === options.length - 1}
          onPress={() => onPress(option.id)}
          testID={testIDPrefix ? `${testIDPrefix}-${option.id}` : undefined}
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  group: {
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
  },
  row: {
    minHeight: MIN_TOUCH + 4,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },
  divider: { borderBottomWidth: 1, borderBottomColor: colors.border },
  indicator: {
    width: INDICATOR,
    height: INDICATOR,
    borderWidth: 2,
    borderColor: colors.inkSubtle,
    alignItems: 'center',
    justifyContent: 'center',
  },
  round: { borderRadius: radii.pill },
  square: { borderRadius: radii.xs },
  indicatorOn: { backgroundColor: colors.primary, borderColor: colors.primary },
  dot: {
    width: INDICATOR / 2 - 2,
    height: INDICATOR / 2 - 2,
    borderRadius: radii.pill,
    backgroundColor: colors.onPrimary,
  },
  text: { flex: 1, gap: 2 },
});
