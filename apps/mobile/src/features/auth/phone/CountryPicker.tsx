import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Icon, Sheet, TextField } from '@/components';
import { pressFeedback, type PressState } from '@/components/interaction';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import { countryOf, flagOf, searchCountries, supportedCountries } from '@/domain/auth';
import { useFocusVisible } from '@/platform';

/** A partir de aquí la lista lleva buscador. */
const SEARCH_FROM = 8;

interface Props {
  value: string;
  regions: readonly string[] | undefined;
  onChange: (code: string) => void;
}

function Option({
  code,
  name,
  dial,
  selected,
  onPress,
}: {
  code: string;
  name: string;
  dial: string;
  selected: boolean;
  onPress: () => void;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityLabel={`${name}, ${dial}`}
      aria-checked={selected}
      onPress={onPress}
      testID={`country-option-${code}`}
      {...focusProps}
      style={(state: PressState) => [
        styles.option,
        selected && styles.optionOn,
        pressFeedback(state, 0.99, focusVisible),
      ]}
    >
      <AppText variant="bodyStrong" style={styles.name}>
        {`${flagOf(code)}  ${name}`}
      </AppText>
      <AppText variant="body" tone="muted">
        {dial}
      </AppText>
    </Pressable>
  );
}

/** Selector de país y prefijo: botón compacto que abre una hoja con los países admitidos. */
export function CountryPicker({ value, regions, onChange }: Props) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const { focusVisible, focusProps } = useFocusVisible();
  const current = countryOf(value);
  const all = supportedCountries(regions);
  const close = () => {
    setOpen(false);
    setQuery('');
  };
  return (
    <View style={styles.wrap}>
      <AppText variant="label">País</AppText>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`País: ${current.name}, ${current.dial}`}
        aria-expanded={open}
        onPress={() => setOpen(true)}
        testID="country-picker"
        {...focusProps}
        style={(state: PressState) => [styles.control, pressFeedback(state, 0.99, focusVisible)]}
      >
        <AppText variant="body" style={styles.name}>
          {`${flagOf(current.code)}  ${current.name} (${current.dial})`}
        </AppText>
        <Icon name="chevron-down" size={18} color={colors.inkSubtle} />
      </Pressable>
      <Sheet visible={open} title="Elige tu país" onClose={close} testID="country-sheet">
        {all.length >= SEARCH_FROM ? (
          <TextField
            label="Buscar país o prefijo"
            value={query}
            onChangeText={setQuery}
            testID="country-search"
          />
        ) : null}
        {searchCountries(all, query).map((c) => (
          <Option
            key={c.code}
            {...c}
            selected={c.code === current.code}
            onPress={() => {
              onChange(c.code);
              close();
            }}
          />
        ))}
      </Sheet>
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
  name: { flex: 1 },
  option: {
    minHeight: MIN_TOUCH,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingHorizontal: spacing.md,
    borderRadius: radii.md,
  },
  optionOn: { backgroundColor: colors.primarySoft },
});
