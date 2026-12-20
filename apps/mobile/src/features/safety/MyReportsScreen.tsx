import { StyleSheet, View } from 'react-native';

import { AppText, Button, EmptyState, ErrorState, LoadingState } from '@/components';
import { colors, spacing } from '@/design';
import { connectedSince } from '@/features/connections/ConnectionsScreen';
import { REPORT_STATUS_LABELS, reportCategoryLabel, type TargetKind } from '@/domain/safety';

import { useMyReports } from './hooks';
import { SafetyPage } from './SafetyPage';

const TARGET_LABELS: Record<TargetKind, string> = {
  assignment_member: 'Persona de una pareja',
  recommendation: 'Persona de «Para ti»',
  match: 'Conexión',
  photo: 'Foto',
  profile: 'Perfil',
  message: 'Mensaje',
  conversation: 'Conversación',
};

/** Mis denuncias (`/safety/reports`): solo estado genérico, nunca el resultado ni la persona. */
export function MyReportsScreen() {
  const query = useMyReports();
  const items = query.data?.pages.flatMap((p) => p.items) ?? [];
  let body;
  if (query.isPending) body = <LoadingState label="Cargando…" />;
  else if (query.isError) {
    body = (
      <ErrorState
        message="No hemos podido cargar tus denuncias."
        onRetry={() => void query.refetch()}
      />
    );
  } else if (items.length === 0) {
    body = (
      <EmptyState
        title="No has enviado denuncias"
        message="Puedes denunciar desde el menú «⋯» de cada persona."
      />
    );
  } else {
    body = (
      <View testID="reports-list">
        <AppText variant="caption" tone="muted">
          Las denuncias se revisan de forma confidencial. Aquí solo ves si se han recibido, están en
          revisión o se han cerrado.
        </AppText>
        {items.map((r) => (
          <View key={r.id} style={styles.row} testID={`report-${r.id}`}>
            <View style={styles.flex}>
              <AppText variant="title">{reportCategoryLabel(r.category)}</AppText>
              <AppText variant="caption" tone="muted">
                {TARGET_LABELS[r.targetKind] ?? 'Persona'} · {connectedSince(r.createdAt)}
              </AppText>
            </View>
            <AppText variant="label" tone="primary">
              {REPORT_STATUS_LABELS[r.status]}
            </AppText>
          </View>
        ))}
        {query.hasNextPage ? (
          <Button
            label="Ver más"
            variant="soft"
            loading={query.isFetchingNextPage}
            onPress={() => void query.fetchNextPage()}
          />
        ) : null}
      </View>
    );
  }
  return (
    <SafetyPage title="Mis denuncias" testID="reports-screen">
      {body}
    </SafetyPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: spacing.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
});
