import { StyleSheet, View } from 'react-native';

import { spacing } from '@/design';

import { Chip } from '../Chip';

export interface ChoiceOption {
  id: string;
  label: string;
  /** Grupo al que pertenece (ver `exclusiveGroups`). */
  group?: string;
}

interface Props {
  options: readonly ChoiceOption[];
  selected: readonly string[];
  onChange: (selected: string[]) => void;
  /** `single`: una sola opción (elegir otra sustituye; volver a pulsar no la quita). */
  mode?: 'single' | 'multiple';
  /** Máximo de opciones seleccionadas (solo `multiple`). */
  max?: number;
  /** Grupos en los que como mucho una opción puede estar activa (al elegir otra se sustituye). */
  exclusiveGroups?: readonly string[];
  /** Se llama al intentar elegir más allá de `max`. */
  onLimitReached?: () => void;
  accessibilityLabel?: string;
  testIDPrefix?: string;
}

/** Aplica una pulsación sobre la selección actual (función pura, probada aparte). */
export function toggleChoice(
  selected: readonly string[],
  option: ChoiceOption,
  config: {
    mode: 'single' | 'multiple';
    max?: number;
    exclusiveGroups?: readonly string[];
    options: readonly ChoiceOption[];
  },
): { next: string[]; limitReached: boolean } {
  if (config.mode === 'single') return { next: [option.id], limitReached: false };
  if (selected.includes(option.id)) {
    return { next: selected.filter((id) => id !== option.id), limitReached: false };
  }
  let base = [...selected];
  if (option.group && config.exclusiveGroups?.includes(option.group)) {
    const sameGroup = new Set(
      config.options.filter((o) => o.group === option.group).map((o) => o.id),
    );
    base = base.filter((id) => !sameGroup.has(id));
  }
  if (config.max !== undefined && base.length >= config.max) {
    return { next: [...selected], limitReached: true };
  }
  return { next: [...base, option.id], limitReached: false };
}

export function ChoiceChips({
  options,
  selected,
  onChange,
  mode = 'multiple',
  max,
  exclusiveGroups,
  onLimitReached,
  accessibilityLabel,
  testIDPrefix,
}: Props) {
  const press = (option: ChoiceOption) => {
    const { next, limitReached } = toggleChoice(selected, option, {
      mode,
      max,
      exclusiveGroups,
      options,
    });
    if (limitReached) onLimitReached?.();
    else onChange(next);
  };
  return (
    <View
      style={styles.wrap}
      accessibilityRole={mode === 'single' ? 'radiogroup' : 'none'}
      accessibilityLabel={accessibilityLabel}
    >
      {options.map((option) => (
        <Chip
          key={option.id}
          label={option.label}
          selected={selected.includes(option.id)}
          onPress={() => press(option)}
          testID={testIDPrefix ? `${testIDPrefix}-${option.id}` : undefined}
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
