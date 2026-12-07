import { StyleSheet, View } from 'react-native';

import { IconButton } from '@/components';
import { spacing } from '@/design';

import type { DeckAction } from './swipe';

interface Props {
  canUndo: boolean;
  disabled?: boolean;
  onDecide: (action: DeckAction) => void;
  onUndo: () => void;
}

/** Barra de acciones siempre visible: los botones hacen lo mismo que el gesto. */
export function ActionBar({ canUndo, disabled, onDecide, onUndo }: Props) {
  return (
    <View style={styles.bar} testID="action-bar">
      <IconButton
        icon="arrow-undo"
        label="Deshacer"
        size="sm"
        disabled={!canUndo || disabled}
        onPress={onUndo}
        testID="action-undo"
      />
      <IconButton
        icon="close"
        label="No encajan"
        tone="no_fit"
        size="md"
        onPress={() => onDecide('no_fit')}
        testID="action-no-fit"
      />
      <IconButton
        icon="flash"
        label="¡Flechazo!"
        tone="fit"
        size="lg"
        onPress={() => onDecide('fit')}
        testID="action-fit"
      />
      <IconButton
        icon="help"
        label="Tengo dudas"
        tone="unsure"
        size="md"
        onPress={() => onDecide('unsure')}
        testID="action-unsure"
      />
      <IconButton
        icon="play-skip-forward"
        label="Saltar"
        tone="skip"
        size="sm"
        onPress={() => onDecide('skip')}
        testID="action-skip"
      />
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },
});
