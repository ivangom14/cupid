import { useState } from 'react';
import { Platform, StyleSheet, TextInput, type TextInputProps } from 'react-native';

import { colors, MIN_TOUCH, radii, spacing, typography } from '@/design';

/** Tamaño mínimo (px CSS) de los campos de texto en web. */
const WEB_FIELD_FONT_SIZE = 16;

interface Props extends Pick<
  TextInputProps,
  | 'value'
  | 'onChangeText'
  | 'placeholder'
  | 'maxLength'
  | 'multiline'
  | 'keyboardType'
  | 'autoCapitalize'
  | 'autoComplete'
  | 'textContentType'
  | 'autoCorrect'
  | 'testID'
  | 'textAlign'
  | 'onBlur'
> {
  accessibilityLabel: string;
  invalid?: boolean;
  describedBy?: string;
}

/** Caja de texto con los estados del sistema de diseño (reposo, foco, error). Uso interno de `components/form`. */
export function FieldInput({
  invalid,
  accessibilityLabel,
  describedBy,
  multiline,
  onBlur,
  ...rest
}: Props) {
  const [focused, setFocused] = useState(false);
  return (
    <TextInput
      {...rest}
      multiline={multiline}
      accessibilityLabel={accessibilityLabel}
      accessibilityHint={describedBy}
      aria-disabled={false}
      placeholderTextColor={colors.inkSubtle}
      onFocus={() => setFocused(true)}
      onBlur={(event) => {
        setFocused(false);
        onBlur?.(event);
      }}
      style={[
        styles.input,
        multiline && styles.multiline,
        focused && styles.focused,
        invalid && styles.invalid,
      ]}
    />
  );
}

const styles = StyleSheet.create({
  input: {
    ...typography.body,
    minHeight: MIN_TOUCH + 4,
    color: colors.ink,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1.5,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    // iOS Safari hace zoom al enfocar campos de menos de 16 px.
    ...Platform.select({ web: { fontSize: WEB_FIELD_FONT_SIZE, outlineWidth: 0 } }),
  },
  multiline: { minHeight: 112, textAlignVertical: 'top', paddingTop: spacing.md },
  focused: { borderColor: colors.stroke },
  invalid: { borderColor: colors.danger },
});
