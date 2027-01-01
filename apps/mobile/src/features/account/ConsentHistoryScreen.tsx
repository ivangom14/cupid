import { useInfiniteQuery } from '@tanstack/react-query';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, ErrorState, LoadingState } from '@/components';
import type { ConsentHistoryItem } from '@/contracts/api.generated';
import { spacing } from '@/design';
import { errorMessage } from '@/domain/auth';
import { DOCUMENT_NAME } from '@/features/auth/documents';
import { useAuth } from '@/session/authContext';

import { AccountPage } from './AccountPage';

const STATUS: Record<ConsentHistoryItem['status'], string> = {
  accepted: 'Aceptado',
  withdrawn: 'Retirado',
};

const CONTEXT: Record<NonNullable<ConsentHistoryItem['context']>, string> = {
  sign_up: 'al crear la cuenta',
  account_settings: 'desde los ajustes',
  password_reset: 'al recuperar la contraseña',
  support: 'por soporte',
  system: 'automáticamente',
};

const dateText = (iso: string) =>
  new Date(iso).toLocaleDateString('es-ES', { day: 'numeric', month: 'long', year: 'numeric' });

/** Historial de consentimientos (`/account/consents`). */
export function ConsentHistoryScreen() {
  const { account, getConsentHistory } = useAuth();
  const history = useInfiniteQuery({
    queryKey: ['account', account?.id, 'consent-history'],
    queryFn: ({ pageParam }) => getConsentHistory(pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    enabled: !!account,
  });
  const items = history.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <AccountPage title="Historial de consentimientos" testID="consent-history-screen">
      {history.isPending ? (
        <LoadingState label="Cargando historial…" />
      ) : history.isError && items.length === 0 ? (
        <ErrorState message={errorMessage(history.error)} onRetry={() => void history.refetch()} />
      ) : items.length === 0 ? (
        <AppText tone="muted" testID="consent-history-empty">
          Todavía no hay registros.
        </AppText>
      ) : (
        <View style={styles.list}>
          {items.map((item, i) => (
            <Card key={`${item.kind}-${item.recordedAt}-${i}`} style={styles.card}>
              <AppText variant="bodyStrong">{DOCUMENT_NAME[item.kind]}</AppText>
              <AppText variant="caption" tone="muted">
                {STATUS[item.status]} el {dateText(item.recordedAt)}
                {item.context ? ` ${CONTEXT[item.context]}` : ''} · versión {item.version}
              </AppText>
            </Card>
          ))}
          {history.isError ? (
            <AppText variant="caption" tone="accent" accessibilityRole="alert">
              {errorMessage(history.error)}
            </AppText>
          ) : null}
          {history.hasNextPage ? (
            <Button
              label="Ver más"
              variant="secondary"
              loading={history.isFetchingNextPage}
              onPress={() => void history.fetchNextPage()}
              testID="consent-history-more"
            />
          ) : null}
        </View>
      )}
    </AccountPage>
  );
}

const styles = StyleSheet.create({ list: { gap: spacing.md }, card: { gap: spacing.xs } });
