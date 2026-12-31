import type { TextInputProps } from 'react-native';
import { StyleSheet, View } from 'react-native';

import { spacing } from '@/design';

import { AppText } from '../AppText';
import { FieldErrorText } from './FieldErrorText';
import { FieldInput } from './FieldInput';

interface Props extends Pick<
  TextInputProps,
  'placeholder' | 'keyboardType' | 'autoCapitalize' | 'autoComplete' | 'textContentType' | 'onBlur'
> {
  label: string;
  value: string;
  onChangeText: (value: string) => void;
  error?: string | null;
  helper?: string;
  /** Con límite se muestra el contador «n/máx». */
  maxLength?: number;
  multiline?: boolean;
  /** Muestra «(opcional)» junto a la etiqueta. */
  optional?: boolean;
  accessibilityLabel?: string;
  testID?: string;
}

export function TextField({
  label,
  value,
  onChangeText,
  error,
  helper,
  maxLength,
  multiline,
  optional,
  accessibilityLabel,
  testID,
  ...rest
}: Props) {
  return (
    <View style={styles.wrap}>
      <AppText variant="label">
        {label}
        {optional ? (
          <AppText variant="caption" tone="muted">
            {' (opcional)'}
          </AppText>
        ) : null}
      </AppText>
      <FieldInput
        {...rest}
        value={value}
        onChangeText={onChangeText}
        maxLength={maxLength}
        multiline={multiline}
        invalid={!!error}
        accessibilityLabel={accessibilityLabel ?? label}
        testID={testID}
      />
      <View style={styles.meta}>
        <View style={styles.flex}>
          {helper ? (
            <AppText variant="caption" tone="muted">
              {helper}
            </AppText>
          ) : null}
        </View>
        {maxLength ? (
          <AppText
            variant="caption"
            tone="muted"
            accessibilityLabel={`${value.length} de ${maxLength} caracteres`}
            testID={testID ? `${testID}-counter` : undefined}
          >
            {`${value.length}/${maxLength}`}
          </AppText>
        ) : null}
      </View>
      <FieldErrorText message={error} testID={testID ? `${testID}-error` : undefined} />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs + 2 },
  flex: { flex: 1 },
  meta: { flexDirection: 'row', gap: spacing.sm },
});
