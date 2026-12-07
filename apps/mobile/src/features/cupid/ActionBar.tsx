import { StyleSheet, View } from 'react-native';

import { AppText, FlechazoMark, IconButton } from '@/components';
import { colors, spacing } from '@/design';
import { VERDICT_LABELS } from '@/domain';

import type { DeckAction } from './deckReducer';

interface Props {
  canUndo: boolean;
  disabled?: boolean;
  onDecide: (action: DeckAction) => void;
  onUndo: () => void;
}

const MARK_SIZE = 36;

/**
 * Barra de acciones siempre visible, al alcance del pulgar: [Deshacer] [✕ No encajan] [¡Flechazo!].
 * Los botones hacen lo mismo que el gesto; el texto bajo cada uno evita depender del color.
 * Los rótulos visibles son decorativos para lectores de pantalla (el botón ya tiene su etiqueta).
 */
export function ActionBar({ canUndo, disabled, onDecide, onUndo }: Props) {
  return (
    <View style={styles.bar} testID="action-bar">
      <View style={[styles.slot, styles.undoSlot]}>
        <IconButton
          icon="arrow-undo"
          label="Deshacer"
          size="sm"
          disabled={!canUndo || disabled}
          onPress={onUndo}
          testID="action-undo"
        />
        <View aria-hidden>
          <AppText variant="caption" tone="muted" style={canUndo ? undefined : styles.dim}>
            Deshacer
          </AppText>
        </View>
      </View>
      <View style={styles.slot}>
        <IconButton
          icon="close"
          label={VERDICT_LABELS.no_fit}
          tone="no_fit"
          size="lg"
          onPress={() => onDecide('no_fit')}
          testID="action-no-fit"
        />
        <View aria-hidden>
          <AppText variant="label" tone="muted">
            {VERDICT_LABELS.no_fit}
          </AppText>
        </View>
      </View>
      <View style={styles.slot}>
        <IconButton
          label={VERDICT_LABELS.fit}
          tone="fit"
          size="lg"
          onPress={() => onDecide('fit')}
          testID="action-fit"
        >
          <FlechazoMark size={MARK_SIZE} color={colors.ink} accentColor={colors.onPrimary} />
        </IconButton>
        <View aria-hidden>
          <AppText variant="label" tone="accent">
            {VERDICT_LABELS.fit}
          </AppText>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  slot: { flex: 1, alignItems: 'center', gap: spacing.xs },
  /** Deshacer es secundario: columna más estrecha y a la izquierda. */
  undoSlot: { flexGrow: 0.7, paddingTop: spacing.sm },
  dim: { opacity: 0.4 },
});
