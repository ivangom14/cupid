import { useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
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
import { MY_PROFILE_KEY } from '@/features/profile-editor/hooks';
import { useAuth } from '@/session/authContext';

import { AccountPage } from './AccountPage';

/** Privacidad y consentimientos (`/account/privacy`). */
export function PrivacyScreen() {
  const router = useRouter();
  const { account, getLegalDocuments, updateConsents } = useAuth();
  const docs = useAsync(getLegalDocuments);
  const { error, run } = useSubmit();
  const queryClient = useQueryClient();
  // Retirar los datos sensibles borra datos del perfil: se avisa antes y se pide confirmación.
  const [confirming, setConfirming] = useState<{ kind: ConsentKind; version: string } | null>(null);
  if (!account) return null;

  const withdraw = async (kind: ConsentKind, version: string) => {
    setConfirming(null);
    const result = await run(() => updateConsents([{ kind, version, granted: false }]));
    // El servidor desactiva «Busco pareja» y borra género y preferencias: se recarga el perfil.
    if (result.ok) void queryClient.invalidateQueries({ queryKey: MY_PROFILE_KEY });
  };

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
                onValueChange={(on) => {
                  if (!on && d.kind === 'sensitive_profile_data') {
                    setConfirming({ kind: d.kind, version: d.version });
                    return;
                  }
                  void run(async () => {
                    await updateConsents([{ kind: d.kind, version: d.version, granted: on }]);
                  });
                }}
                testID={`toggle-${d.kind}`}
              />
            ),
          )}
          {confirming ? (
            <Card style={styles.card} testID="withdraw-confirm">
              <AppText variant="title" accessibilityRole="alert">
                ¿Retirar el permiso de datos sensibles?
              </AppText>
              <AppText variant="body" tone="muted">
                Se borrarán tu género y a quién quieres conocer, y «Busco pareja» se desactivará.
                Seguirás pudiendo usar cupii como Cupido. Puedes volver a dar el permiso cuando
                quieras.
              </AppText>
              <Button
                label="Retirar y borrar esos datos"
                variant="danger"
                onPress={() => void withdraw(confirming.kind, confirming.version)}
                testID="withdraw-confirm-yes"
              />
              <Button
                label="Cancelar"
                variant="secondary"
                onPress={() => setConfirming(null)}
                testID="withdraw-confirm-no"
              />
            </Card>
          ) : null}
          <FieldErrorText message={error} testID="privacy-error" />
        </View>
      )}
      <Button
        label="Historial de consentimientos"
        variant="secondary"
        onPress={() => router.push('/account/consents')}
        testID="open-consent-history"
      />
      <Button
        label="Descargar mis datos"
        variant="secondary"
        onPress={() => router.push('/account/export')}
        testID="open-export"
      />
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
