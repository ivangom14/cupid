import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, Chip, ErrorState, LoadingState, Screen } from '@/components';
import { spacing } from '@/design';
import { openPublicPage } from '@/features/legal';
import { useAuth } from '@/session/authContext';

import { DOCUMENT_NAME } from './documents';
import { useAsync } from './useAsync';

export const DRAFT_LABEL = 'Borrador — pendiente de revisión jurídica';

/** Documentos legales provisionales (`/auth/legal`). Pública: no exige sesión. */
export function LegalDocumentsScreen() {
  const router = useRouter();
  const { getLegalDocuments } = useAuth();
  const docs = useAsync(getLegalDocuments);
  return (
    <Screen
      testID="legal-screen"
      footer={
        <Button
          label="Volver"
          variant="secondary"
          onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))}
          testID="legal-back"
        />
      }
    >
      <AppText variant="h1" accessibilityRole="header">
        Condiciones y privacidad
      </AppText>
      <Card style={styles.draft} testID="legal-draft-notice">
        <AppText variant="bodyStrong">{DRAFT_LABEL}</AppText>
        <AppText variant="caption" tone="muted">
          Estos textos son provisionales y todavía no tienen validez jurídica definitiva. Pueden
          cambiar antes del lanzamiento; si cambian, te pediremos que los aceptes de nuevo.
        </AppText>
      </Card>
      {docs.loading ? (
        <LoadingState label="Cargando documentos…" />
      ) : docs.error ? (
        <ErrorState message={docs.error} onRetry={() => void docs.reload()} />
      ) : (
        (docs.data ?? []).map((d) => (
          <Card key={d.kind} style={styles.doc} testID={`doc-${d.kind}`}>
            <AppText variant="title" accessibilityRole="header">
              {d.title || DOCUMENT_NAME[d.kind]}
            </AppText>
            <View style={styles.tags}>
              <Chip label={`Versión ${d.version}`} tone="outline" size="sm" />
              <Chip label={d.required ? 'Obligatorio' : 'Opcional'} tone="neutral" size="sm" />
              {d.provisional ? <Chip label="Borrador" tone="accent" size="sm" /> : null}
            </View>
            <AppText variant="body" tone="muted">
              {d.summary}
            </AppText>
            {d.url ? (
              <Button
                label="Leer el texto completo"
                variant="secondary"
                accessibilityHint="Se abre en el navegador"
                onPress={() => openPublicPage(d.url!)}
                testID={`read-${d.kind}`}
              />
            ) : null}
            {d.provisional ? (
              <AppText variant="caption" tone="subtle">
                {DRAFT_LABEL}
              </AppText>
            ) : null}
          </Card>
        ))
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  draft: { gap: spacing.xs },
  doc: { gap: spacing.sm },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
