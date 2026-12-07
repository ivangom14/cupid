import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, ConnectorMark } from '@/components';
import { colors, spacing } from '@/design';
import type { Activity } from '@/session/SessionProvider';

interface Props {
  activity: Activity;
  onRestart: () => void;
  onUndo?: () => void;
}

/** Final de la baraja: agradecimiento y resumen real de la actividad local. Sin cifras inventadas. */
export function DeckSummary({ activity, onRestart, onUndo }: Props) {
  const rows: { label: string; value: number }[] = [
    { label: 'Evaluadas', value: activity.evaluated },
    { label: 'Flechazos', value: activity.fit },
    { label: 'Con dudas', value: activity.unsure },
    { label: 'No encajan', value: activity.noFit },
    { label: 'Saltadas', value: activity.skipped },
  ];
  return (
    <View style={styles.wrap} testID="deck-summary">
      <ConnectorMark size={88} />
      <AppText variant="h2" style={styles.center} accessibilityRole="header">
        ¡Gracias por ser Cupido!
      </AppText>
      <AppText tone="muted" style={styles.center}>
        Has visto todas las parejas de la demo. Cada recomendación tuya ayuda a que alguien conozca
        a la persona adecuada.
      </AppText>
      <Card style={styles.summary}>
        <AppText variant="overline" tone="subtle">
          Tu actividad en esta sesión
        </AppText>
        {rows.map((r) => (
          <View key={r.label} style={styles.row}>
            <AppText>{r.label}</AppText>
            <AppText variant="bodyStrong" testID={`summary-${r.label}`}>
              {r.value}
            </AppText>
          </View>
        ))}
      </Card>
      <Button label="Volver a empezar la demo" onPress={onRestart} icon="refresh" />
      <AppText variant="caption" tone="muted" style={styles.center}>
        Solo reinicia el recorrido: tu actividad se conserva.
      </AppText>
      {onUndo ? <Button label="Deshacer la última" variant="ghost" onPress={onUndo} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: 'center', gap: spacing.md, paddingVertical: spacing.lg },
  center: { textAlign: 'center' },
  summary: { alignSelf: 'stretch', gap: spacing.sm },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingTop: spacing.sm,
  },
});
