import { StyleSheet, View } from 'react-native';

import { AppText, Button, FlechazoMark, LoadingState, StatTile } from '@/components';
import { colors, radii, spacing } from '@/design';
import type { CupidActivityDay, CupidCounts } from '@/domain';

import { useCupidActivity } from './hooks';

/** Alto máximo de las barras de los últimos días (derivado de la escala de espaciado). */
const BAR_MAX = spacing.xxxl * 2;
const BAR_MIN = spacing.xxs;

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const summary = (c: CupidCounts) =>
  `${plural(c.evaluated, 'evaluada', 'evaluadas')} · ${plural(c.fits, 'flechazo', 'flechazos')}`;

const PERIODS: { key: 'today' | 'last7Days' | 'last30Days'; label: string }[] = [
  { key: 'today', label: 'Hoy' },
  { key: 'last7Days', label: 'Últimos 7 días' },
  { key: 'last30Days', label: 'Últimos 30 días' },
];

/** `AAAA-MM-DD` → «12 dic» (sin zona horaria: el día ya viene en UTC del servidor). */
const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
export function dayLabel(day: string): string {
  const [, m, d] = day.split('-');
  const month = MONTHS[Number(m) - 1];
  return month && d ? `${Number(d)} ${month}` : day;
}

function DayBars({ days }: { days: CupidActivityDay[] }) {
  const max = Math.max(1, ...days.map((d) => d.evaluated));
  return (
    <View
      style={styles.bars}
      accessible
      accessibilityLabel={`Actividad de los últimos ${days.length} días. ${days
        .map((d) => `${dayLabel(d.day)}: ${plural(d.evaluated, 'evaluada', 'evaluadas')}`)
        .join('. ')}`}
      testID="activity-bars"
    >
      {days.map((d) => (
        <View key={d.day} style={styles.barSlot}>
          <View
            style={[
              styles.bar,
              { height: Math.max(BAR_MIN, Math.round((d.evaluated / max) * BAR_MAX)) },
              d.evaluated === 0 ? styles.barEmpty : null,
            ]}
            testID={`bar-${d.day}`}
          />
        </View>
      ))}
    </View>
  );
}

/**
 * «Mi actividad como Cupido» en cuentas: cifras del servidor (nunca locales). Sin parejas, perfiles,
 * fotos, aciertos, rankings ni reputación.
 */
export function CupidActivityCard() {
  const query = useCupidActivity();
  if (query.isPending) return <LoadingState label="Cargando tu actividad…" />;
  if (query.isError || !query.data) {
    return (
      <View style={styles.box} accessibilityRole="alert" testID="activity-error">
        <AppText tone="muted">No hemos podido cargar tu actividad.</AppText>
        <Button
          label="Reintentar"
          variant="secondary"
          icon="refresh"
          onPress={() => void query.refetch()}
        />
      </View>
    );
  }
  const a = query.data;
  const days = a.recentDays.slice(-14);
  return (
    <View style={styles.box} testID="cupid-activity">
      <View style={styles.row}>
        <StatTile icon="people-outline" value={a.totals.evaluated} label="Parejas evaluadas" />
        <StatTile
          leading={<FlechazoMark size={spacing.xl} />}
          value={a.totals.fits}
          label="Flechazos"
        />
      </View>
      <View style={styles.row}>
        <StatTile icon="close" value={a.totals.noFits} label="No encajan" />
      </View>
      <View style={styles.periods}>
        {PERIODS.map((p) => (
          <View key={p.key} style={styles.period}>
            <AppText variant="label">{p.label}</AppText>
            <AppText variant="caption" tone="muted">
              {summary(a[p.key])}
            </AppText>
          </View>
        ))}
      </View>
      {days.length > 0 ? (
        <View style={styles.chart}>
          <AppText variant="label">Últimos 14 días</AppText>
          <DayBars days={days} />
        </View>
      ) : null}
      <AppText variant="caption" tone="muted">
        Cuando haya parejas que se conozcan gracias a la comunidad, lo verás aquí.
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { gap: spacing.md },
  row: { flexDirection: 'row', gap: spacing.md },
  periods: {
    gap: spacing.xs,
    backgroundColor: colors.backgroundAlt,
    borderRadius: radii.md,
    padding: spacing.md,
  },
  period: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.sm },
  chart: { gap: spacing.sm },
  bars: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: spacing.xs,
    height: BAR_MAX,
  },
  barSlot: { flex: 1, justifyContent: 'flex-end' },
  bar: { backgroundColor: colors.primary, borderRadius: radii.xs },
  barEmpty: { backgroundColor: colors.primaryLine },
});
