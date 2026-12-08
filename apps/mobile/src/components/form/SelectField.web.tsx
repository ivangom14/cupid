import type { CSSProperties } from 'react';
import { StyleSheet, View } from 'react-native';

import { colors, MIN_TOUCH, radii, spacing, typography } from '@/design';
import { useFocusVisible } from '@/platform';

import { AppText } from '../AppText';
import { focusRing } from '../interaction';
import { FieldErrorText } from './FieldErrorText';
import type { SelectFieldProps } from './selectField.types';

export type { SelectFieldProps, SelectOption } from './selectField.types';

/** Tamaño mínimo para que iOS Safari no haga zoom al enfocar el campo. */
const WEB_FIELD_FONT_SIZE = 16;
const FONT = `${typography.body.fontFamily}, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif`;

const ring: CSSProperties = {
  outlineWidth: focusRing.outlineWidth,
  outlineStyle: focusRing.outlineStyle,
  outlineColor: focusRing.outlineColor,
  outlineOffset: focusRing.outlineOffset,
};

/** El `<select>` en sí (separado para poder renderizarlo a HTML en pruebas). */
export function NativeSelect({
  label,
  value,
  options,
  placeholder,
  onChange,
  error,
  invalid,
  testID,
}: Omit<SelectFieldProps, 'hideLabel'>) {
  const { focusVisible, focusProps } = useFocusVisible();
  const style: CSSProperties = {
    width: '100%',
    boxSizing: 'border-box',
    minHeight: MIN_TOUCH + 4,
    fontSize: WEB_FIELD_FONT_SIZE,
    fontFamily: FONT,
    color: value ? colors.ink : colors.inkSubtle,
    backgroundColor: colors.surface,
    borderStyle: 'solid',
    borderWidth: 1.5,
    borderColor: error || invalid ? colors.danger : colors.border,
    borderRadius: radii.md,
    paddingLeft: spacing.md,
    paddingRight: spacing.sm,
    outline: 'none',
    ...(focusVisible ? ring : null),
  };
  return (
    <select
      value={value ?? ''}
      onChange={(event) => onChange(event.target.value)}
      aria-label={label}
      aria-invalid={error || invalid ? true : undefined}
      data-testid={testID}
      id={testID}
      {...focusProps}
      style={style}
    >
      <option value="" disabled>
        {placeholder}
      </option>
      {options.map((option) => (
        <option key={option.value} value={option.value} disabled={option.disabled}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

/**
 * Selector web: `<select>` nativo (en iOS abre la rueda del sistema). El anillo de foco solo
 * aparece con el teclado (`:focus-visible`); al tocar o hacer clic no hay contorno.
 */
export function SelectField({
  label,
  value,
  options,
  placeholder,
  onChange,
  error,
  invalid,
  hideLabel,
  testID,
}: SelectFieldProps) {
  return (
    <View style={styles.wrap}>
      {hideLabel ? null : <AppText variant="label">{label}</AppText>}
      <NativeSelect
        label={label}
        value={value}
        options={options}
        placeholder={placeholder}
        onChange={onChange}
        error={error}
        invalid={invalid}
        testID={testID}
      />
      <FieldErrorText message={error} testID={`${testID}-error`} />
    </View>
  );
}

const styles = StyleSheet.create({ wrap: { gap: spacing.xs + 2 } });
