import { StyleSheet, View } from 'react-native';

import { colors, radii, spacing } from '@/design';

import { AppText } from './AppText';
import { Icon, type IconName } from './Icon';
import { SimulatedTag } from './SimulatedTag';

interface Props {
  value: number | string;
  label: string;
  icon?: IconName;
  /** `local` = dato de esta sesión; `example` = cifra de ejemplo. */
  tag?: 'local' | 'example';
  /** @deprecated Usar `tag="example"`. */
  simulated?: boolean;
}

export function StatTile({ value, label, icon, tag, simulated }: Props) {
  const example = tag === 'example' || simulated;
  const suffix = example ? ' (ejemplo)' : tag === 'local' ? ' (esta sesión)' : '';
  return (
    <View style={styles.tile} accessible accessibilityLabel={`${label}: ${value}${suffix}`}>
      <View style={styles.top}>
        {icon ? <Icon name={icon} size={18} color={colors.primary} /> : null}
        <AppText variant="h1" tone="primary" style={styles.value}>
          {value}
        </AppText>
      </View>
      <AppText variant="caption" tone="muted">
        {label}
      </AppText>
      {example ? <SimulatedTag label={simulated ? 'Simulado' : 'Ejemplo'} /> : null}
      {tag === 'local' ? (
        <AppText variant="overline" tone="subtle" style={styles.local}>
          Esta sesión
        </AppText>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  tile: {
    flex: 1,
    minWidth: 92,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.md,
    gap: spacing.xs,
  },
  top: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs + 2 },
  value: { fontSize: 28, lineHeight: 32 },
  local: { fontSize: 12, lineHeight: 16 },
});
