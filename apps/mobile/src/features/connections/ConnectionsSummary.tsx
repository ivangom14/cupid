import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, StatTile } from '@/components';
import { spacing } from '@/design';

import { useConnectionList } from './hooks';

/** Resumen de «Mis conexiones» en el perfil (cuentas): cifra real y enlace a la lista. */
export function ConnectionsSummary() {
  const router = useRouter();
  const query = useConnectionList();
  const count = query.data?.pages.reduce((n, p) => n + p.items.length, 0);
  const more = query.data?.pages.at(-1)?.nextCursor != null;
  return (
    <View style={styles.box} testID="connections-summary">
      <View style={styles.row}>
        <StatTile
          icon="link-outline"
          value={count === undefined ? '–' : `${count}${more ? '+' : ''}`}
          label="Conexiones activas"
        />
      </View>
      {query.isError ? (
        <AppText variant="caption" tone="muted">
          No hemos podido cargar tus conexiones.
        </AppText>
      ) : null}
      <Button
        label="Ver mis conexiones"
        variant="soft"
        onPress={() => router.push('/connections')}
        testID="open-connections"
      />
    </View>
  );
}

const styles = StyleSheet.create({
  box: { gap: spacing.md },
  row: { flexDirection: 'row', gap: spacing.md },
});
