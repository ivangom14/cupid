/** @deprecated Fase 1: usar `DemoBadge` (cabecera) o `SimulatedTag`. */
import { StyleSheet, Text, View } from 'react-native';

import { colors, radii, spacing } from '@/design';

export function SimulatedBadge({ label = 'Datos de demostración' }: { label?: string }) {
  return (
    <View style={styles.badge} accessible accessibilityLabel={label}>
      <Text style={styles.text}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    alignSelf: 'flex-start',
    backgroundColor: colors.accentSoft,
    paddingHorizontal: spacing.sm + 2,
    paddingVertical: 3,
    borderRadius: radii.pill,
  },
  text: { fontSize: 11.5, fontWeight: '800', color: '#A8400F', letterSpacing: 0.3 },
});
