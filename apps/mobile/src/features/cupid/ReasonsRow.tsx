import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Chip, Icon } from '@/components';
import { colors, MIN_TOUCH, spacing } from '@/design';
import { REASON_LABELS, type AffinityReason } from '@/domain';

interface Props {
  /** Solo motivos que los datos del par sustentan (`applicableReasons`). */
  reasons: AffinityReason[];
  selected: AffinityReason[];
  onToggle: (reason: AffinityReason) => void;
}

/** «¿Por qué?»: motivos opcionales, plegados por defecto. Nunca bloquea la decisión. */
export function ReasonsRow({ reasons, selected, onToggle }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <View style={styles.wrap}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="¿Por qué? (opcional)"
        accessibilityState={{ expanded: open }}
        onPress={() => setOpen((o) => !o)}
        style={styles.header}
        testID="reasons-toggle"
      >
        <AppText variant="label" tone="muted">
          ¿Por qué? (opcional)
          {selected.length > 0 ? ` · ${selected.length}` : ''}
        </AppText>
        <Icon name={open ? 'chevron-down' : 'chevron-forward'} size={16} color={colors.inkMuted} />
      </Pressable>
      {open ? (
        <View style={styles.chips}>
          {reasons.map((r) => (
            <Chip
              key={r}
              label={REASON_LABELS[r]}
              size="sm"
              selected={selected.includes(r)}
              onPress={() => onToggle(r)}
            />
          ))}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs },
  header: {
    minHeight: MIN_TOUCH,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.xs,
  },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm, justifyContent: 'center' },
});
