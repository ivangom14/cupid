import { useState } from 'react';
import { Platform, Pressable, StyleSheet, TextInput, View } from 'react-native';

import { colors, MIN_TOUCH, radii, spacing, typography } from '@/design';
import { useFocusVisible } from '@/platform';

import { AppText } from '../AppText';
import { pressFeedback, type PressState } from '../interaction';
import { FieldErrorText } from './FieldErrorText';

/** Tamaño mínimo (px CSS) de los campos de texto en web (evita el zoom de Safari). */
const WEB_FIELD_FONT_SIZE = 16;

interface Props {
  label: string;
  value: string;
  onChangeText: (value: string) => void;
  /** `password` para acceder; `new-password` para crear o cambiar (los gestores proponen una). */
  purpose: 'current' | 'new';
  error?: string | null;
  helper?: string;
  placeholder?: string;
  onSubmitEditing?: () => void;
  onBlur?: () => void;
  testID?: string;
}

/** Campo de contraseña con botón accesible «Mostrar / Ocultar» y ayudas para gestores de contraseñas. */
export function PasswordField({
  label,
  value,
  onChangeText,
  purpose,
  error,
  helper,
  placeholder,
  onSubmitEditing,
  onBlur,
  testID,
}: Props) {
  const [visible, setVisible] = useState(false);
  const [focused, setFocused] = useState(false);
  const { focusVisible, focusProps } = useFocusVisible();
  const current = purpose === 'current';
  return (
    <View style={styles.wrap}>
      <AppText variant="label">{label}</AppText>
      <View style={[styles.box, focused && styles.focused, !!error && styles.invalid]}>
        <TextInput
          value={value}
          onChangeText={onChangeText}
          placeholder={placeholder}
          placeholderTextColor={colors.inkSubtle}
          secureTextEntry={!visible}
          autoCapitalize="none"
          autoCorrect={false}
          spellCheck={false}
          autoComplete={current ? 'current-password' : 'new-password'}
          textContentType={current ? 'password' : 'newPassword'}
          passwordRules={current ? undefined : 'minlength: 10; maxlength: 128;'}
          returnKeyType={onSubmitEditing ? 'done' : undefined}
          onSubmitEditing={onSubmitEditing}
          onFocus={() => setFocused(true)}
          onBlur={() => {
            setFocused(false);
            onBlur?.();
          }}
          accessibilityLabel={label}
          testID={testID}
          style={styles.input}
        />
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
          aria-pressed={visible}
          onPress={() => setVisible((v) => !v)}
          testID={testID ? `${testID}-toggle` : undefined}
          {...focusProps}
          style={(state: PressState) => [styles.toggle, pressFeedback(state, 0.97, focusVisible)]}
        >
          <AppText variant="label" tone="primary">
            {visible ? 'Ocultar' : 'Mostrar'}
          </AppText>
        </Pressable>
      </View>
      {helper ? (
        <AppText variant="caption" tone="muted">
          {helper}
        </AppText>
      ) : null}
      <FieldErrorText message={error} testID={testID ? `${testID}-error` : undefined} />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs + 2 },
  box: {
    flexDirection: 'row',
    alignItems: 'center',
    minHeight: MIN_TOUCH + 4,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1.5,
    borderColor: colors.border,
    paddingLeft: spacing.md,
  },
  input: {
    ...typography.body,
    flex: 1,
    minHeight: MIN_TOUCH + 4,
    color: colors.ink,
    paddingVertical: spacing.sm,
    ...Platform.select({ web: { fontSize: WEB_FIELD_FONT_SIZE, outlineWidth: 0 } }),
  },
  toggle: {
    minHeight: MIN_TOUCH,
    minWidth: MIN_TOUCH,
    paddingHorizontal: spacing.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  focused: { borderColor: colors.primary },
  invalid: { borderColor: colors.danger },
});
