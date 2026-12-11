import { StyleSheet, View } from 'react-native';

import { useDataSourceKind } from '@/data/DataSourceProvider';
import { colors, radii, spacing } from '@/design';

import { AppText } from './AppText';

/**
 * Indicador discreto y permanente de que todo el contenido es de demostración. Nunca aparece con una
 * cuenta real (fuente `api`, Fase 4): allí nada es ficticio.
 */
export function DemoBadge() {
  if (useDataSourceKind() === 'api') return null;
  return (
    <View
      accessible
      accessibilityLabel="Modo demostración: perfiles y datos ficticios"
      style={styles.badge}
    >
      <View style={styles.dot} />
      <AppText variant="overline" tone="muted" style={styles.text}>
        Demo
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs + 2,
    paddingHorizontal: spacing.sm + 2,
    paddingVertical: spacing.xs,
    borderRadius: radii.pill,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  dot: { width: 7, height: 7, borderRadius: radii.pill, backgroundColor: colors.lime },
  text: { fontSize: 12, lineHeight: 16 },
});
