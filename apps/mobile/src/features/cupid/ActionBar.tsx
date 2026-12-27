import type { ReactNode } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, FlechazoMark, Icon } from '@/components';
import { pressFeedback, type PressState } from '@/components/interaction';
import { colors, radii, shadows, spacing, strokes, verdictColors } from '@/design';
import { VERDICT_LABELS } from '@/domain';
import { useFocusVisible } from '@/platform';

import type { DeckAction } from './deckReducer';

interface Props {
  onDecide: (action: DeckAction) => void;
  disabled?: boolean;
}

const MARK_SIZE = 30;
const ICON_SIZE = 24;
const HEIGHT = 60;

function Verdict({
  action,
  onDecide,
  disabled,
  children,
}: {
  action: DeckAction;
  onDecide: (action: DeckAction) => void;
  disabled?: boolean;
  children: ReactNode;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  const fit = action === 'fit';
  const label = fit ? VERDICT_LABELS.fit : VERDICT_LABELS.no_fit;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      aria-disabled={!!disabled}
      disabled={disabled}
      onPress={() => onDecide(action)}
      testID={fit ? 'action-fit' : 'action-no-fit'}
      {...focusProps}
      style={(state: PressState) => [
        styles.verdict,
        fit ? styles.fit : styles.noFit,
        state.pressed ? shadows.stickerPressed : shadows.sticker,
        disabled && styles.disabled,
        pressFeedback(state, 0.97, focusVisible),
      ]}
    >
      {children}
      <View aria-hidden>
        <AppText variant="title" style={styles.text}>
          {label}
        </AppText>
      </View>
    </Pressable>
  );
}

/**
 * Barra de veredicto siempre visible, al alcance del pulgar (Verbena): [✕ No encajan] [¡Flechazo!].
 * Dos botones anchos tipo pegatina (borde y sombra de tinta); «¡Flechazo!» es más ancho y en
 * mandarina. Hacen lo mismo que el gesto. Binario y sin deshacer.
 */
export function ActionBar({ onDecide, disabled }: Props) {
  return (
    <View style={styles.bar} testID="action-bar">
      <Verdict action="no_fit" onDecide={onDecide} disabled={disabled}>
        <Icon name="close" size={ICON_SIZE} color={colors.ink} />
      </Verdict>
      <Verdict action="fit" onDecide={onDecide} disabled={disabled}>
        <FlechazoMark size={MARK_SIZE} tone="onAccent" />
      </Verdict>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: 'row', gap: spacing.md, paddingBottom: 4 },
  verdict: {
    flex: 1,
    height: HEIGHT,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.sm,
    borderRadius: radii.pill,
    borderWidth: strokes.bold,
    borderColor: colors.stroke,
  },
  fit: { flex: 1.25, backgroundColor: verdictColors.fit.solid },
  noFit: { backgroundColor: colors.surface },
  text: { color: colors.ink, fontSize: 17 },
  disabled: { opacity: 0.4 },
});
