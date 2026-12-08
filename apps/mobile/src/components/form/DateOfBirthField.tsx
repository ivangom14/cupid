import { useMemo } from 'react';
import { StyleSheet, View } from 'react-native';

import { spacing } from '@/design';
import {
  MONTH_NAMES_ES,
  birthYearRange,
  daysInMonth,
  declaredAge,
  parseBirthDate,
  type BirthDateParts,
} from '@/domain/profile';

import { AppText } from '../AppText';
import { FieldErrorText } from './FieldErrorText';
import { SelectField } from './SelectField';
import type { SelectOption } from './selectField.types';

interface Props {
  value: BirthDateParts;
  onChange: (value: BirthDateParts) => void;
  /** Mensaje bajo el campo. Lo decide quien usa el campo (cuándo mostrarlo y con qué texto). */
  error?: string | null;
  /** Fecha de referencia para los años y la edad declarada (por defecto, hoy). */
  today?: Date;
  testID?: string;
}

const MONTH_OPTIONS: SelectOption[] = MONTH_NAMES_ES.map((label, index) => ({
  value: String(index + 1),
  label,
}));

/** Edad declarada si la fecha es real, no futura y razonable; nunca «verificada». */
function ageText(value: BirthDateParts, today: Date): string | null {
  const iso = parseBirthDate(value);
  if (!iso) return null;
  const age = declaredAge(iso, today);
  if (age < 0 || age > 130) return null;
  return `${age} ${age === 1 ? 'año' : 'años'} (edad declarada)`;
}

const asNumber = (text: string) => (/^[0-9]+$/.test(text) ? Number(text) : null);

/** Opciones de día: 1 … días del mes. Si lo elegido quedó imposible se conserva, no se corrige. */
function dayOptions(value: BirthDateParts): SelectOption[] {
  const month = asNumber(value.month);
  const year = asNumber(value.year);
  const monthValid = month !== null && month >= 1 && month <= 12;
  // Sin año, febrero admite el 29 (puede ser bisiesto); sin mes, hasta 31.
  const max = monthValid ? daysInMonth(year ?? 2000, month) : 31;
  const chosen = asNumber(value.day);
  const days = Array.from({ length: max }, (_, i) => i + 1);
  if (chosen !== null && chosen > max) days.push(chosen);
  return days.map((d) => ({ value: String(d), label: String(d) }));
}

/** Años de `hoy − 18` a `hoy − 99`; un año ya elegido fuera de rango se conserva visible. */
function yearOptions(value: BirthDateParts, today: Date): SelectOption[] {
  const years = birthYearRange(today);
  const chosen = asNumber(value.year);
  if (chosen !== null && !years.includes(chosen)) years.push(chosen);
  years.sort((a, b) => b - a);
  return years.map((y) => ({ value: String(y), label: String(y) }));
}

/**
 * Fecha de nacimiento con tres selectores (Día, Mes en texto, Año). Nunca corrige en silencio: si
 * cambiar el mes o el año deja un día imposible, la selección se conserva y `error` lo explica.
 */
export function DateOfBirthField({ value, onChange, error, today, testID }: Props) {
  const now = useMemo(() => today ?? new Date(), [today]);
  const days = useMemo(() => dayOptions(value), [value]);
  const years = useMemo(() => yearOptions(value, now), [value, now]);
  const age = ageText(value, now);
  const id = (part: string) => (testID ? `${testID}-${part}` : `field-birthDate-${part}`);
  return (
    <View style={styles.wrap} accessibilityRole="none" testID={testID}>
      <AppText variant="label" accessibilityRole="header">
        Fecha de nacimiento
      </AppText>
      <View style={styles.row}>
        <View style={styles.day}>
          <SelectField
            label="Día"
            hideLabel
            placeholder="Día"
            value={value.day || null}
            options={days}
            onChange={(day) => onChange({ ...value, day })}
            invalid={!!error}
            testID={id('day')}
          />
        </View>
        <View style={styles.month}>
          <SelectField
            label="Mes"
            hideLabel
            placeholder="Mes"
            value={value.month || null}
            options={MONTH_OPTIONS}
            onChange={(month) => onChange({ ...value, month })}
            invalid={!!error}
            testID={id('month')}
          />
        </View>
        <View style={styles.year}>
          <SelectField
            label="Año"
            hideLabel
            placeholder="Año"
            value={value.year || null}
            options={years}
            onChange={(year) => onChange({ ...value, year })}
            invalid={!!error}
            testID={id('year')}
          />
        </View>
      </View>
      {age ? (
        <AppText variant="caption" tone="primary" testID={id('age')}>
          {age}
        </AppText>
      ) : (
        <AppText variant="caption" tone="muted">
          Solo se mostrará tu edad, nunca tu fecha.
        </AppText>
      )}
      <FieldErrorText message={error} testID={id('error')} />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs + 2 },
  row: { flexDirection: 'row', gap: spacing.sm, alignItems: 'flex-start' },
  day: { flex: 1 },
  month: { flex: 1.7 },
  year: { flex: 1.2 },
});
