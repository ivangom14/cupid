import { useState } from 'react';
import { StyleSheet, TextInput, type TextInputProps } from 'react-native';

import { colors, MIN_TOUCH, radii, spacing, typography } from '@/design';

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
  | 'autoCorrect'
  | 'testID'
  | 'textAlign'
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
  ...rest
}: Props) {
  const [focused, setFocused] = useState(false);
  return (
    <TextInput
      {...rest}
      multiline={multiline}
      accessibilityLabel={accessibilityLabel}
      accessibilityHint={describedBy}
      accessibilityState={{ disabled: false }}
      placeholderTextColor={colors.inkSubtle}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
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
  },
  multiline: { minHeight: 112, textAlignVertical: 'top', paddingTop: spacing.md },
  focused: { borderColor: colors.primary },
  invalid: { borderColor: colors.danger },
});
