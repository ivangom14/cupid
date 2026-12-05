import { StyleSheet, Text, View } from 'react-native';

import { colors, radii, spacing, typography } from '@/design';

interface Props {
  value: number | string;
  label: string;
  simulated?: boolean;
}

export function StatTile({ value, label, simulated }: Props) {
  return (
    <View
      style={styles.tile}
      accessible
      accessibilityLabel={`${label}: ${value}${simulated ? ' (simulado)' : ''}`}
    >
      <Text style={styles.value}>{value}</Text>
      <Text style={styles.label}>{label}</Text>
      {simulated ? <Text style={styles.sim}>Simulado</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  tile: {
    flex: 1,
    minWidth: 92,
    backgroundColor: colors.primarySoft,
    borderRadius: radii.md,
    padding: spacing.md,
    gap: 2,
  },
  value: { fontSize: 28, fontWeight: '900', color: colors.primary },
  label: { ...typography.caption, color: colors.ink },
  sim: { fontSize: 10.5, fontWeight: '800', color: '#A8400F' },
});
