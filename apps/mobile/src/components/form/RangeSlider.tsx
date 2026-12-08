import { StyleSheet, View } from 'react-native';

import { spacing } from '@/design';

import { AppText } from '../AppText';
import { FieldErrorText } from './FieldErrorText';
import { SliderBase } from './SliderBase';

interface Props {
  label: string;
  /** `[mínimo, máximo]`, con mínimo ≤ máximo: los controles nunca se cruzan. */
  value: readonly [number, number];
  onChange: (value: [number, number]) => void;
  min: number;
  max: number;
  step?: number;
  unit: string;
  /** Nombres accesibles de cada control. */
  thumbLabels: readonly [string, string];
  shortLabels?: readonly [string, string];
  /** testID de los controles (`pref-age-min`, `pref-age-max`). */
  thumbTestIDs: readonly [string, string];
  error?: string | null;
  testID: string;
}

/** Rango de dos controles con valor visible «25 – 38 años». */
export function RangeSlider({
  label,
  value,
  onChange,
  min,
  max,
  step = 1,
  unit,
  thumbLabels,
  shortLabels,
  thumbTestIDs,
  error,
  testID,
}: Props) {
  return (
    <View style={styles.wrap} testID={testID}>
      <View style={styles.header}>
        <AppText variant="label">{label}</AppText>
        <AppText variant="title" tone="primary" testID={`${testID}-value`}>
          {`${value[0]} – ${value[1]} ${unit}`}
        </AppText>
      </View>
      <SliderBase
        scale={{ min, max, step }}
        values={value}
        onChange={([low, high]) => onChange([low ?? value[0], high ?? value[1]])}
        thumbLabels={thumbLabels}
        shortLabels={shortLabels}
        thumbTestIDs={thumbTestIDs}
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
