import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components';
import { colors, radii, spacing } from '@/design';
import {
  formatDate,
  formatMonth,
  LEVEL_COUNT,
  LEVELS,
  type ReputationHistory,
} from '@/domain/reputation';

/** Evolución de nivel por mes (barras sencillas) con texto alternativo y cambios de nivel. */
export function HistoryChart({ history }: { history: ReputationHistory }) {
  const { points, levelChanges } = history;
  if (points.length === 0 && levelChanges.length === 0) {
    return (
      <AppText tone="muted" testID="history-empty">
        Aún no hay historial: tu evolución aparecerá aquí con el tiempo.
      </AppText>
    );
  }
  const summary = points
    .map((p) => `${formatMonth(p.month).long}: ${LEVELS[p.level].name}`)
    .join('; ');
  return (
    <View style={styles.box}>
      {points.length > 0 ? (
        <View
          style={styles.chart}
          accessible
          accessibilityRole="image"
          accessibilityLabel={`Evolución de tu nivel. ${summary}`}
          testID="history-chart"
        >
          {points.map((p) => (
            <View key={p.month} style={styles.column}>
              <View style={styles.plot}>
                <View style={[styles.bar, { height: `${(p.level / LEVEL_COUNT) * 100}%` }]} />
              </View>
              <AppText variant="overline" tone="subtle" numberOfLines={1}>
                {formatMonth(p.month).short}
              </AppText>
            </View>
          ))}
        </View>
      ) : null}
      {levelChanges.map((c) => (
        <AppText key={c.at} variant="caption" tone="muted">
          {formatDate(c.at)}: {LEVELS[c.toLevel].name}
        </AppText>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { gap: spacing.sm },
  chart: { flexDirection: 'row', gap: spacing.xs },
  column: { flex: 1, alignItems: 'center', gap: spacing.xs },
  plot: { height: spacing.huge * 2, width: '100%', justifyContent: 'flex-end' },
  bar: { width: '100%', borderRadius: radii.xs, backgroundColor: colors.primary },
});
