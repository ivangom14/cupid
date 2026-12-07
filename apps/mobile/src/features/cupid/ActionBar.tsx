import { StyleSheet, View } from 'react-native';

import { AppText, FlechazoMark, IconButton } from '@/components';
import { spacing } from '@/design';
import { VERDICT_LABELS } from '@/domain';

import type { DeckAction } from './deckReducer';

interface Props {
  onDecide: (action: DeckAction) => void;
  disabled?: boolean;
}

const MARK_SIZE = 44;

/**
 * Barra de acciones siempre visible, al alcance del pulgar: [✕ No encajan] [¡Flechazo!].
 * Solo dos botones, centrados; hacen lo mismo que el gesto. El texto bajo cada uno evita depender
 * del color y es decorativo para lectores de pantalla (el botón ya tiene su etiqueta).
 */
export function ActionBar({ onDecide, disabled }: Props) {
  return (
    <View style={styles.bar} testID="action-bar">
      <View style={styles.slot}>
        <View>
          <IconButton
            icon="close"
            label={VERDICT_LABELS.no_fit}
            tone="no_fit"
            size="lg"
            disabled={disabled}
            onPress={() => onDecide('no_fit')}
            testID="action-no-fit"
          />
        </View>
        <View aria-hidden>
          <AppText variant="label" tone="muted">
            {VERDICT_LABELS.no_fit}
          </AppText>
        </View>
      </View>
      <View style={styles.slot}>
        <View>
          <IconButton
            label={VERDICT_LABELS.fit}
            tone="fit"
            size="xl"
            disabled={disabled}
            onPress={() => onDecide('fit')}
            testID="action-fit"
          >
            <FlechazoMark size={MARK_SIZE} tone="onAccent" />
          </IconButton>
        </View>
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
    alignItems: 'flex-end',
    justifyContent: 'center',
    gap: spacing.xxxl + spacing.lg,
  },
  slot: { alignItems: 'center', gap: spacing.xs },
});
