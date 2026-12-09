import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  Card,
  ErrorState,
  FieldErrorText,
  LoadingState,
  ToggleRow,
} from '@/components';
import { spacing } from '@/design';
import type { ConsentKind } from '@/domain/auth';
import { DOCUMENT_NAME } from '@/features/auth/documents';
import { useAsync } from '@/features/auth/useAsync';
import { useSubmit } from '@/features/auth/useSubmit';
import { useAuth } from '@/session/authContext';

import { AccountPage } from './AccountPage';

/** Privacidad y consentimientos (`/account/privacy`). */
export function PrivacyScreen() {
  const router = useRouter();
  const { account, getLegalDocuments, updateConsents } = useAuth();
  const docs = useAsync(getLegalDocuments);
  const { error, run } = useSubmit();
  if (!account) return null;

  const stateOf = (kind: ConsentKind) => account.consents.find((c) => c.kind === kind);
  const granted = (kind: ConsentKind) => {
    const c = stateOf(kind);
    return !!c && c.status === 'accepted' && c.current;
  };

  return (
    <AccountPage title="Privacidad" testID="privacy-screen">
      <AppText variant="body" tone="muted">
        Aquí ves qué has aceptado. Lo opcional puedes retirarlo cuando quieras; lo obligatorio es
        necesario para usar cupii.
      </AppText>
      {docs.loading ? (
        <LoadingState label="Cargando documentos…" />
      ) : docs.error ? (
        <ErrorState message={docs.error} onRetry={() => void docs.reload()} />
      ) : (
        <View style={styles.list}>
          {(docs.data ?? []).map((d) =>
            d.required ? (
              <Card key={d.kind} style={styles.card} testID={`consent-${d.kind}`}>
                <AppText variant="bodyStrong">{DOCUMENT_NAME[d.kind]}</AppText>
                <AppText variant="caption" tone="muted">
                  Obligatorio ·{' '}
                  {granted(d.kind) ? `Aceptado, versión ${stateOf(d.kind)?.version}` : 'Pendiente'}
                </AppText>
              </Card>
            ) : (
              <ToggleRow
                key={d.kind}
                title={DOCUMENT_NAME[d.kind]}
                description={`Opcional · versión ${d.version}. ${d.summary}`}
                value={granted(d.kind)}
                onValueChange={(on) =>
                  void run(() =>
                    updateConsents([{ kind: d.kind, version: d.version, granted: on }]),
                  )
                }
                testID={`toggle-${d.kind}`}
              />
            ),
          )}
          <FieldErrorText message={error} testID="privacy-error" />
        </View>
      )}
      <Button
        label="Leer los documentos"
        variant="secondary"
        onPress={() => router.push('/auth/legal')}
        testID="read-documents"
      />
    </AccountPage>
  );
}

const styles = StyleSheet.create({ list: { gap: spacing.md }, card: { gap: spacing.xs } });
