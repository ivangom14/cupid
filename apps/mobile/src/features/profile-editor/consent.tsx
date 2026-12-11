// Consentimiento `sensitive_profile_data` (Fase 4): «Busco pareja» exige un consentimiento vigente
// (género y preferencias son datos sensibles). Solo en cuentas; la demo no lo necesita.
import { useRouter } from 'expo-router';
import { useCallback, useContext, useState } from 'react';
import { Pressable, StyleSheet } from 'react-native';

import { AppText, Card, FieldErrorText, OptionRows } from '@/components';
import { MIN_TOUCH, spacing } from '@/design';
import { useRepositories } from '@/data/DataSourceProvider';
import { errorMessage } from '@/domain/auth';
import { AuthContext } from '@/session/authContext';

export const SENSITIVE_KIND = 'sensitive_profile_data' as const;
export const LEGAL_DRAFT_LABEL = 'Borrador — pendiente de revisión jurídica';

/**
 * Estado del consentimiento de datos sensibles y acción para concederlo (con la versión vigente
 * del documento). `required` es false en la demo (no hay cuenta ni servidor).
 */
export function useSensitiveConsent() {
  const auth = useContext(AuthContext);
  const server = useRepositories().me.source === 'api';
  const required = server && !!auth?.account;
  const state = auth?.account?.consents.find((c) => c.kind === SENSITIVE_KIND);
  const granted = !required || (!!state && state.status === 'accepted' && state.current);

  const grant = useCallback(async () => {
    if (!auth) throw new Error('No auth context.');
    const docs = await auth.getLegalDocuments();
    const doc = docs.find((d) => d.kind === SENSITIVE_KIND);
    if (!doc) throw new Error('Missing sensitive data document.');
    await auth.updateConsents([{ kind: SENSITIVE_KIND, version: doc.version, granted: true }]);
  }, [auth]);

  return { required, granted, grant };
}

/**
 * Tarjeta de consentimiento: casilla + enlace a los documentos (borrador jurídico). Marcar la casilla
 * lo registra; si no se acepta, el modo «Busco pareja» no se activa.
 */
export function ConsentCard({
  onGrant,
  onGranted,
  onDismiss,
}: {
  onGrant: () => Promise<void>;
  onGranted: () => void;
  onDismiss?: () => void;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggle = async () => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await onGrant();
      onGranted();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card style={styles.card} testID="consent-card" accessibilityLiveRegion="polite">
      <AppText variant="title" accessibilityRole="header">
        Para buscar pareja necesitamos tu permiso
      </AppText>
      <AppText variant="body" tone="muted">
        Tu género y a quién quieres conocer son datos sensibles. Solo se usan para proponerte
        personas y nunca se muestran en tu perfil. Puedes retirar el permiso cuando quieras en
        Privacidad.
      </AppText>
      <OptionRows
        mode="checkbox"
        options={[{ id: 'accept', label: 'Consiento el tratamiento de estos datos' }]}
        selected={[]}
        onPress={() => void toggle()}
        accessibilityLabel="Consentimiento de datos sensibles"
        testIDPrefix="consent-check"
      />
      <Pressable
        accessibilityRole="link"
        accessibilityLabel={`Leer los documentos legales. ${LEGAL_DRAFT_LABEL}`}
        onPress={() => router.push('/auth/legal')}
        style={styles.link}
        testID="consent-legal-link"
      >
        <AppText variant="label" tone="primary">
          Leer los documentos
        </AppText>
        <AppText variant="caption" tone="muted">
          {LEGAL_DRAFT_LABEL}
        </AppText>
      </Pressable>
      <FieldErrorText message={error} testID="consent-error" />
      {onDismiss ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Ahora no"
          onPress={onDismiss}
          style={styles.link}
          testID="consent-dismiss"
        >
          <AppText variant="label" tone="muted">
            Ahora no
          </AppText>
        </Pressable>
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.md },
  link: { minHeight: MIN_TOUCH, justifyContent: 'center' },
});
