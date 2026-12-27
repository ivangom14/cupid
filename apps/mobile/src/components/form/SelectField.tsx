import { useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, View } from 'react-native';

import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import { useFocusVisible } from '@/platform';

import { AppText } from '../AppText';
import { Icon } from '../Icon';
import { pressFeedback, type PressState } from '../interaction';
import { FieldErrorText } from './FieldErrorText';
import type { SelectFieldProps } from './selectField.types';

export type { SelectFieldProps, SelectOption } from './selectField.types';

/**
 * Selector nativo: un botón que abre una hoja modal con la lista de opciones (en web se usa el
 * `<select>` del navegador, ver `SelectField.web.tsx`).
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
  const [open, setOpen] = useState(false);
  const { focusVisible, focusProps } = useFocusVisible();
  const current = options.find((o) => o.value === value) ?? null;
  return (
    <View style={styles.wrap}>
      {hideLabel ? null : <AppText variant="label">{label}</AppText>}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={label}
        accessibilityValue={{ text: current?.label ?? placeholder }}
        aria-expanded={open}
        onPress={() => setOpen(true)}
        testID={testID}
        {...focusProps}
        style={(state: PressState) => [
          styles.control,
          (!!error || !!invalid) && styles.invalid,
          pressFeedback(state, 0.99, focusVisible),
        ]}
      >
        <AppText variant="body" tone={current ? 'default' : 'subtle'} style={styles.value}>
          {current?.label ?? placeholder}
        </AppText>
        <Icon name="chevron-down" size={18} color={colors.inkSubtle} />
      </Pressable>
      <FieldErrorText message={error} testID={`${testID}-error`} />
      <Modal
        visible={open}
        transparent
        animationType="fade"
        onRequestClose={() => setOpen(false)}
        testID={`${testID}-sheet`}
      >
        <View style={styles.backdrop}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Cerrar"
            style={styles.dismiss}
            onPress={() => setOpen(false)}
            testID={`${testID}-dismiss`}
          />
          <View style={styles.sheet}>
            <AppText variant="title" accessibilityRole="header">
              {label}
            </AppText>
            <ScrollView
              style={styles.list}
              keyboardShouldPersistTaps="handled"
              showsVerticalScrollIndicator={false}
            >
              {options.map((option) => {
                const selected = option.value === value;
                return (
                  <Pressable
                    key={option.value}
                    accessibilityRole="menuitem"
                    accessibilityLabel={option.label}
                    aria-selected={selected}
                    aria-disabled={!!option.disabled}
                    disabled={option.disabled}
                    onPress={() => {
                      onChange(option.value);
                      setOpen(false);
                    }}
                    testID={`${testID}-option-${option.value}`}
                    style={(state: PressState) => [
                      styles.option,
                      selected && styles.optionOn,
                      option.disabled && styles.disabled,
                      pressFeedback(state, 0.99),
                    ]}
                  >
                    <AppText variant="bodyStrong" tone={selected ? 'primary' : 'default'}>
                      {option.label}
                    </AppText>
                    {selected ? (
                      <Icon name="checkmark" size={20} color={colors.primaryInk} />
                    ) : null}
                  </Pressable>
                );
              })}
            </ScrollView>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Cerrar"
              onPress={() => setOpen(false)}
              style={styles.close}
              testID={`${testID}-close`}
            >
              <AppText variant="label" tone="primary">
                Cerrar
              </AppText>
            </Pressable>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs + 2 },
  control: {
    minHeight: MIN_TOUCH + 4,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1.5,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
  },
  invalid: { borderColor: colors.danger },
  value: { flex: 1 },
  backdrop: { flex: 1, justifyContent: 'flex-end', backgroundColor: colors.overlay },
  dismiss: { flex: 1 },
  sheet: {
    maxHeight: '70%',
    backgroundColor: colors.surface,
    borderTopLeftRadius: radii.xl,
    borderTopRightRadius: radii.xl,
    padding: spacing.lg,
    gap: spacing.sm,
  },
  list: { flexGrow: 0 },
  option: {
    minHeight: MIN_TOUCH,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: spacing.md,
    borderRadius: radii.md,
  },
  optionOn: { backgroundColor: colors.primarySoft },
  disabled: { opacity: 0.4 },
  close: { minHeight: MIN_TOUCH, alignItems: 'center', justifyContent: 'center' },
});
