import { StyleSheet, View } from 'react-native';

import { AppText, Button, FlechazoMark, LoadingState, StatTile } from '@/components';
import { spacing } from '@/design';

import { useCupidImpact } from './hooks';

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/**
 * «Mi impacto» (cuentas con Cupido): cifras agregadas y propias del servidor. Nunca listas,
 * perfiles, fechas por pareja, rankings ni porcentajes. Texto honesto: «Has contribuido a N
 * conexiones», nunca «enamorado».
 */
export function ImpactCard() {
  const query = useCupidImpact();
  if (query.isPending) return <LoadingState label="Cargando tu impacto…" />;
  if (query.isError || !query.data) {
    return (
      <View style={styles.box} accessibilityRole="alert" testID="impact-error">
        <AppText tone="muted">No hemos podido cargar tu impacto.</AppText>
        <Button
          label="Volver a cargar"
          variant="secondary"
          icon="refresh"
          onPress={() => void query.refetch()}
        />
      </View>
    );
  }
  const i = query.data;
  return (
    <View style={styles.box} testID="cupid-impact">
      <AppText variant="h2" testID="impact-headline">
        {i.connections === 0
          ? 'Aún no has contribuido a ninguna conexión'
          : `Has contribuido a ${plural(i.connections, 'conexión', 'conexiones')}`}
      </AppText>
      <View style={styles.row}>
        <StatTile
          leading={<FlechazoMark size={spacing.xl} />}
          value={i.supportedPairs}
          label="Parejas respaldadas"
        />
        <StatTile icon="people-outline" value={i.recommendations} label="Recomendaciones" />
      </View>
      <AppText variant="caption" tone="muted">
        Cuentan tus Flechazos en parejas que la comunidad respaldó. No se muestran personas ni
        parejas concretas.
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { gap: spacing.md },
  row: { flexDirection: 'row', gap: spacing.md },
});
