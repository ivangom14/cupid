import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Card, DateOfBirthField, ErrorState, LoadingState } from '@/components';
import { spacing } from '@/design';
import { AuthError, type ConsentKind } from '@/domain/auth';
import { birthDateFromParts, partsFromBirthDate, validateBirthDateParts } from '@/domain/profile';
import type { BirthDateParts } from '@/domain/profile';
import { birthDateMessage } from '@/features/profile-editor/messages';
import { useAuth } from '@/session/authContext';

import { AgeLockedScreen } from './AgeLockedScreen';
import { AuthScreen } from './AuthScreen';
import { CheckRow } from './CheckRow';
import { DocumentChecks } from './DocumentChecks';
import { mandatoryChecks, toggled } from './documents';
import { useAsync } from './useAsync';
import { useSubmit } from './useSubmit';

const isAgeRefusal = (error: unknown): boolean =>
  error instanceof AuthError &&
  error.failure.kind === 'api' &&
  (error.failure.code === 'age_declaration_locked' || error.failure.code === 'underage');

/** Requisitos pendientes: documentos y edad declarada (`/auth/requirements`). */
export function RequirementsScreen() {
  const router = useRouter();
  const { account, getLegalDocuments, updateConsents, declareAge, refreshAccount } = useAuth();
  const needDocs = !!account?.requirements.includes('accept_documents');
  const needAge = !!account?.requirements.includes('declare_age');
  const docs = useAsync(async () => (needDocs ? getLegalDocuments() : []));
  const { busy, error, run } = useSubmit();
  const today = useMemo(() => new Date(), []);
  const [birth, setBirth] = useState<BirthDateParts>(() => partsFromBirthDate(account?.birthDate));
  const [adult, setAdult] = useState(false);
  const [accepted, setAccepted] = useState<ReadonlySet<ConsentKind>>(new Set());
  const [attempted, setAttempted] = useState(false);
  // El servidor puede bloquear la declaración antes de que la cuenta se haya refrescado.
  const [ageLocked, setAgeLocked] = useState(false);

  if (!account) return null;
  if (ageLocked || account.ageDeclarationLocked) return <AgeLockedScreen />;

  const pending = mandatoryChecks(docs.data ?? []).filter(
    (d) => !account.consents.some((c) => c.kind === d.kind && c.current && c.status === 'accepted'),
  );
  const birthCode = validateBirthDateParts(birth, today);
  const birthError = attempted && needAge && birthCode ? birthDateMessage(birthCode, birth) : null;
  const adultError = attempted && needAge && !adult ? 'Confirma que eres mayor de 18 años.' : null;
  const docsMissing = needDocs && !pending.every((d) => accepted.has(d.kind));

  const submit = async () => {
    setAttempted(true);
    // Una fecha de menor de edad SÍ se envía: el servidor la registra y bloquea nuevos intentos.
    const invalidBirth = birthCode !== null && birthCode !== 'underage';
    if (docsMissing || (needAge && (invalidBirth || !adult))) return;
    const iso = birthDateFromParts(birth);
    const result = await run(async () => {
      if (needDocs && pending.length > 0) {
        await updateConsents(
          pending.map((d) => ({ kind: d.kind, version: d.version, granted: true })),
        );
      }
      if (needAge && iso) await declareAge(iso, adult);
      if (!needAge && pending.length === 0) await refreshAccount();
    });
    if (result.ok) router.replace('/');
    else if (isAgeRefusal(result.error)) {
      setAgeLocked(true);
      void refreshAccount().catch(() => undefined);
    }
  };

  return (
    <AuthScreen
      title="Un último paso"
      subtitle="Necesitamos completar esto antes de que entres."
      error={error}
      primary={{
        label: 'Continuar',
        onPress: () => void submit(),
        loading: busy,
        disabled: needDocs && (docs.loading || !!docs.error),
        testID: 'requirements-submit',
      }}
      testID="requirements-screen"
    >
      <View style={styles.form}>
        {needDocs ? (
          docs.loading ? (
            <LoadingState label="Cargando documentos…" />
          ) : docs.error ? (
            <ErrorState message={docs.error} onRetry={() => void docs.reload()} />
          ) : (
            <View style={styles.block} testID="pending-documents">
              <AppText variant="title" accessibilityRole="header">
                Documentos actualizados
              </AppText>
              <DocumentChecks
                documents={pending}
                accepted={accepted}
                onToggle={(kind, on) => setAccepted((s) => toggled(s, kind, on))}
                onRead={() => router.push('/auth/legal')}
              />
              {attempted && docsMissing ? (
                <AppText variant="caption" tone="onAccentSoft" accessibilityRole="alert">
                  Acepta los documentos para continuar.
                </AppText>
              ) : null}
            </View>
          )
        ) : null}
        {needAge ? (
          <View style={styles.block} testID="age-section">
            <AppText variant="title" accessibilityRole="header">
              Tu edad
            </AppText>
            <DateOfBirthField value={birth} onChange={setBirth} error={birthError} today={today} />
            <CheckRow
              label="Confirmo que soy mayor de 18 años"
              checked={adult}
              onChange={setAdult}
              testID="confirm-adult"
            />
            {adultError ? (
              <AppText variant="caption" tone="onAccentSoft" accessibilityRole="alert">
                {adultError}
              </AppText>
            ) : null}
            <Card>
              <AppText variant="caption" tone="muted" testID="age-notice">
                Es una edad declarada por ti: cupii no la verifica con documentos. Comprueba la
                fecha antes de continuar: si indicas que eres menor, la declaración queda bloqueada.
                Una vez declarada, tu fecha de nacimiento no se puede cambiar desde la app. Solo se
                mostrará tu edad, nunca tu fecha.
              </AppText>
            </Card>
          </View>
        ) : null}
      </View>
    </AuthScreen>
  );
}

const styles = StyleSheet.create({
  form: { gap: spacing.xl },
  block: { gap: spacing.md },
});
