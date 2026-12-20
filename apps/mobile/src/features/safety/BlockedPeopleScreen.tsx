import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import type { BlockOut } from '@/contracts/api.generated';
import { AppText, Button, EmptyState, ErrorState, LoadingState } from '@/components';
import { colors, radii, spacing } from '@/design';
import { connectedSince } from '@/features/connections/ConnectionsScreen';

import { useBlockedPeople, useUnblock } from './hooks';
import { describeSafetyFailure } from './messages';
import { SafetyPage } from './SafetyPage';

const personName = (b: BlockOut) => b.person.firstName ?? 'Esta persona';

/** Personas bloqueadas (`/safety/blocked`): lista paginada y desbloqueo con confirmación. */
export function BlockedPeopleScreen() {
  const query = useBlockedPeople();
  const unblock = useUnblock();
  const [confirming, setConfirming] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const items = query.data?.pages.flatMap((p) => p.items) ?? [];

  const confirm = (block: BlockOut) => {
    setFailure(null);
    unblock.mutate(block.id, {
      onSuccess: () => setConfirming(null),
      onError: (error) => setFailure(describeSafetyFailure(error)),
    });
  };

  let body;
  if (query.isPending) body = <LoadingState label="Cargando…" />;
  else if (query.isError) {
    body = (
      <ErrorState
        message="No hemos podido cargar tus bloqueos."
        onRetry={() => void query.refetch()}
      />
    );
  } else if (items.length === 0) {
    body = (
      <EmptyState
        title="No has bloqueado a nadie"
        message="Si bloqueas a alguien, aparecerá aquí y podrás desbloquearlo cuando quieras."
      />
    );
  } else {
    body = (
      <View style={styles.list} testID="blocked-list">
        {items.map((b) => (
          <View key={b.id} style={styles.row} testID={`blocked-${b.id}`}>
            <View style={styles.rowHead}>
              <View style={styles.flex}>
                <AppText variant="title">{b.person.firstName ?? 'Persona sin nombre'}</AppText>
                <AppText variant="caption" tone="subtle">
                  Bloqueada el {connectedSince(b.createdAt)}
                </AppText>
              </View>
              {confirming === b.id ? null : (
                <Button
                  label="Desbloquear"
                  variant="soft"
                  onPress={() => {
                    setFailure(null);
                    setConfirming(b.id);
                  }}
                  accessibilityLabel={`Desbloquear a ${personName(b)}`}
                  testID={`unblock-${b.id}`}
                />
              )}
            </View>
            {confirming === b.id ? (
              <View style={styles.confirm} accessibilityRole="alert" testID="unblock-confirm">
                <AppText variant="bodyStrong">¿Desbloquear a {personName(b)}?</AppText>
                <AppText variant="caption" tone="muted">
                  Podréis volver a aparecer en propuestas. No se restaura nada de lo anterior: ni
                  conexiones, ni propuestas, ni parejas. No le avisaremos.
                </AppText>
                {failure ? (
                  <AppText variant="caption" tone="accent" testID="unblock-error">
                    {failure}
                  </AppText>
                ) : null}
                <View style={styles.actions}>
                  <Button
                    label="Cancelar"
                    variant="ghost"
                    disabled={unblock.isPending}
                    style={styles.flex}
                    onPress={() => setConfirming(null)}
                  />
                  <Button
                    label="Desbloquear"
                    loading={unblock.isPending}
                    style={styles.flex}
                    onPress={() => confirm(b)}
                    testID="unblock-confirm-button"
                  />
                </View>
              </View>
            ) : null}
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
    <SafetyPage title="Personas bloqueadas" testID="blocked-screen">
      {body}
    </SafetyPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  list: { gap: spacing.sm },
  row: {
    gap: spacing.sm,
    paddingVertical: spacing.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
  rowHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  confirm: {
    gap: spacing.sm,
    backgroundColor: colors.primarySoft,
    borderRadius: radii.md,
    padding: spacing.md,
  },
  actions: { flexDirection: 'row', gap: spacing.sm },
});
