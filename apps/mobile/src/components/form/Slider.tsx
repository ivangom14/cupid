import { StyleSheet, View } from 'react-native';

import { spacing } from '@/design';

import { AppText } from '../AppText';
import { FieldErrorText } from './FieldErrorText';
import { SliderBase } from './SliderBase';

interface Props {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min: number;
  max: number;
  step?: number;
  /** Unidad tras el valor («km»). */
  unit: string;
  error?: string | null;
  testID: string;
}

/**
 * Deslizador de un solo control. El valor guardado se muestra tal cual aunque no esté en la rejilla
 * (52 km con paso 5); solo se redondea cuando la persona mueve el control.
 */
export function Slider({ label, value, onChange, min, max, step = 1, unit, error, testID }: Props) {
  const text = `${value} ${unit}`;
  return (
    <View style={styles.wrap}>
      <View style={styles.header}>
        <AppText variant="label">{label}</AppText>
        <AppText variant="title" tone="primary" testID={`${testID}-value`}>
          {text}
        </AppText>
      </View>
      <SliderBase
        scale={{ min, max, step }}
        values={[value]}
        onChange={([next]) => onChange(next ?? value)}
        thumbLabels={[label]}
        thumbTestIDs={[testID]}
        formatValue={(v) => `${v} ${unit}`}
        testID={testID}
      />
      <FieldErrorText message={error} testID={`${testID}-error`} />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
});
