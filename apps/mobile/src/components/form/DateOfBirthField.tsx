import { StyleSheet, View } from 'react-native';

import { spacing } from '@/design';
import { declaredAge, parseBirthDate, type BirthDateParts } from '@/domain/profile';

import { AppText } from '../AppText';
import { FieldErrorText } from './FieldErrorText';
import { FieldInput } from './FieldInput';

interface Props {
  value: BirthDateParts;
  onChange: (value: BirthDateParts) => void;
  error?: string | null;
  /** Fecha de referencia para la edad declarada (por defecto, hoy). */
  today?: Date;
  testID?: string;
}

const digitsOnly = (text: string) => text.replace(/[^0-9]/g, '');

/** Edad declarada si la fecha es real, no futura y razonable; nunca «verificada». */
function ageText(value: BirthDateParts, today: Date): string | null {
  const iso = parseBirthDate(value);
  if (!iso) return null;
  const age = declaredAge(iso, today);
  if (age < 0 || age > 130) return null;
  return `${age} ${age === 1 ? 'año' : 'años'} (edad declarada)`;
}

export function DateOfBirthField({ value, onChange, error, today, testID }: Props) {
  const age = ageText(value, today ?? new Date());
  const part = (key: keyof BirthDateParts, label: string, max: number, flex: number) => (
    <View style={{ flex }}>
      <FieldInput
        value={value[key]}
        onChangeText={(text) => onChange({ ...value, [key]: digitsOnly(text) })}
        maxLength={max}
        keyboardType="number-pad"
        placeholder={label}
        accessibilityLabel={label}
        invalid={!!error}
        autoComplete="off"
        testID={testID ? `${testID}-${key}` : undefined}
      />
    </View>
  );
  return (
    <View style={styles.wrap} accessibilityRole="none">
      <AppText variant="label" accessibilityRole="header">
        Fecha de nacimiento
      </AppText>
      <View style={styles.row}>
        {part('day', 'Día', 2, 1)}
        {part('month', 'Mes', 2, 1)}
        {part('year', 'Año', 4, 1.6)}
      </View>
      {age ? (
        <AppText variant="caption" tone="primary" testID={testID ? `${testID}-age` : undefined}>
          {age}
        </AppText>
      ) : (
        <AppText variant="caption" tone="muted">
          Solo se mostrará tu edad, nunca tu fecha.
        </AppText>
      )}
      <FieldErrorText message={error} testID={testID ? `${testID}-error` : undefined} />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs + 2 },
  row: { flexDirection: 'row', gap: spacing.sm },
});
