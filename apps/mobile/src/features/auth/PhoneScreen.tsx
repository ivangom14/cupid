import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components';
import { brand } from '@/config/brand';
import { spacing } from '@/design';
import {
  AuthError,
  errorCode,
  isCompleteCode,
  type ConsentKind,
  type LegalDocument,
} from '@/domain/auth';
import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';
import { DocumentChecks } from './DocumentChecks';
import { mandatoryChecks, toAcceptances, toggled } from './documents';
import { CodeStep, NumberStep } from './phone/PhoneSteps';
import { retryAfter, usePhoneFlow } from './phone/usePhoneFlow';
import { useCountdown } from './useCountdown';
import { useSubmit } from './useSubmit';

const RETRY_MESSAGE = 'Algo se ha cruzado al entrar. Inténtalo de nuevo.';

/** Entrar o crear la cuenta con el teléfono (`/auth/phone`). */
export function PhoneScreen() {
  const router = useRouter();
  const { providers, requestPhoneCode, verifyPhone, getLegalDocuments } = useAuth();
  const flow = usePhoneFlow(requestPhoneCode);
  const verify = useSubmit();
  const { left: verifyWait, restart: restartVerifyWait } = useCountdown(0);
  const [docs, setDocs] = useState<LegalDocument[] | null>(null);
  const [accepted, setAccepted] = useState<ReadonlySet<ConsentKind>>(new Set());

  const back = () => (router.canGoBack() ? router.back() : router.replace('/auth'));
  const backAction = { label: 'Volver', onPress: back, testID: 'phone-back' };

  if (!providers.phone) {
    return (
      <AuthScreen title="Entrar con tu teléfono" secondary={[backAction]} testID="phone-screen">
        <AppText variant="body" tone="muted" testID="phone-unavailable">
          El acceso con teléfono no está disponible ahora mismo.
        </AppText>
      </AuthScreen>
    );
  }

  const submit = async () => {
    flow.setCodeAttempted(true);
    flow.clearSendError();
    if (!isCompleteCode(flow.code) || verifyWait > 0) return;
    const result = await verify.run(() =>
      verifyPhone({
        phone: flow.phone.trim(),
        region: flow.region,
        code: flow.code,
        acceptedDocuments: docs ? toAcceptances(docs, accepted) : undefined,
      }),
    );
    if (result.ok) {
      router.replace('/');
      return;
    }
    const failed = errorCode(result.error);
    if (failed === 'documents_required' && !docs) {
      // Cuenta nueva: hay que aceptar condiciones y privacidad; el código sigue siendo válido.
      const loaded = await verify.run(async () =>
        setDocs(mandatoryChecks(await getLegalDocuments())),
      );
      if (loaded.ok) verify.setError(null);
    } else if (failed === 'invalid_or_expired_code') {
      setDocs(null);
    } else if (failed === 'document_version_outdated') {
      setDocs(null);
      setAccepted(new Set());
    } else if (
      failed === 'invalid_request' &&
      result.error instanceof AuthError &&
      result.error.failure.kind === 'api' &&
      result.error.failure.status === 409
    ) {
      verify.setError(RETRY_MESSAGE);
    } else {
      const seconds = retryAfter(result.error);
      if (seconds > 0) restartVerifyWait(seconds);
    }
  };

  const onNumber = flow.step === 'number';
  const needsDocs = !onNumber && docs !== null;
  const canConfirm = !!docs?.length && docs.every((d) => accepted.has(d.kind));

  return (
    <AuthScreen
      title={onNumber ? 'Entrar con tu teléfono' : 'Escribe el código'}
      subtitle={onNumber ? 'Si no tienes cuenta, la creamos con tu número.' : undefined}
      error={onNumber ? flow.sendError : (verify.error ?? flow.sendError)}
      primary={
        onNumber
          ? {
              label: flow.wait > 0 ? `Enviarme un código en ${flow.wait} s` : 'Enviarme un código',
              onPress: () => void flow.sendFirst(),
              loading: flow.sending,
              disabled: flow.wait > 0,
              testID: 'phone-send',
            }
          : {
              label:
                verifyWait > 0
                  ? `Espera ${verifyWait} s`
                  : needsDocs
                    ? 'Aceptar y continuar'
                    : 'Continuar',
              onPress: () => void submit(),
              loading: verify.busy,
              disabled: verifyWait > 0 || (needsDocs && !canConfirm),
              testID: 'phone-continue',
            }
      }
      secondary={[backAction]}
      testID="phone-screen"
    >
      {onNumber ? (
        <>
          <NumberStep flow={flow} regions={providers.phoneRegions} />
          <AppText variant="caption" tone="muted">
            cupii es solo para mayores de {brand.minAge} años.
          </AppText>
        </>
      ) : (
        <>
          {docs ? (
            <View style={styles.docs}>
              <AppText variant="bodyStrong">Para crear tu cuenta necesitamos que aceptes:</AppText>
              <DocumentChecks
                documents={docs}
                accepted={accepted}
                onToggle={(kind, on) => setAccepted((s) => toggled(s, kind, on))}
                onRead={() => router.push('/auth/legal')}
              />
            </View>
          ) : null}
          <CodeStep
            flow={{
              ...flow,
              changeNumber: () => {
                setDocs(null);
                verify.setError(null);
                flow.changeNumber();
              },
              resend: () => {
                verify.setError(null);
                return flow.resend();
              },
            }}
          />
        </>
      )}
    </AuthScreen>
  );
}

const styles = StyleSheet.create({ docs: { gap: spacing.sm } });
