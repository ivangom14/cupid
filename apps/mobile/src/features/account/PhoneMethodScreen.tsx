import { useRouter } from 'expo-router';
import { useState } from 'react';

import { AppText } from '@/components';
import { isCompleteCode } from '@/domain/auth';
import { CodeStep, NumberStep } from '@/features/auth/phone/PhoneSteps';
import { retryAfter, usePhoneFlow } from '@/features/auth/phone/usePhoneFlow';
import { useCountdown } from '@/features/auth/useCountdown';
import { useSubmit } from '@/features/auth/useSubmit';
import { useAuth } from '@/session/authContext';

import { AccountPage } from './AccountPage';

/** Añadir o cambiar el número de la cuenta (`/account/phone`). */
export function PhoneMethodScreen() {
  const router = useRouter();
  const { account, providers, requestLinkPhoneCode, linkPhone } = useAuth();
  const flow = usePhoneFlow(requestLinkPhoneCode);
  const confirm = useSubmit();
  const { left: confirmWait, restart } = useCountdown(0);
  const [done, setDone] = useState(false);
  // Se fija al entrar: tras vincular, el título no debe cambiar de «Añadir» a «Cambiar».
  const [title] = useState(account?.methods.phone ? 'Cambiar número' : 'Añadir número');
  if (!account) return null;

  if (done) {
    return (
      <AccountPage
        title="Número guardado"
        primary={{
          label: 'Listo',
          onPress: () => router.replace('/account'),
          testID: 'phone-done',
        }}
        testID="phone-done-screen"
      >
        <AppText variant="body" tone="muted">
          Ya puedes entrar en cupii con este número.
        </AppText>
      </AccountPage>
    );
  }

  if (!providers.phone) {
    return (
      <AccountPage title={title} testID="phone-method-screen">
        <AppText variant="body" tone="muted" testID="phone-unavailable">
          El teléfono no está disponible ahora mismo.
        </AppText>
      </AccountPage>
    );
  }

  const submit = async () => {
    flow.setCodeAttempted(true);
    flow.clearSendError();
    if (!isCompleteCode(flow.code) || confirmWait > 0) return;
    const result = await confirm.run(() => linkPhone(flow.phone.trim(), flow.region, flow.code));
    if (result.ok) setDone(true);
    else {
      const seconds = retryAfter(result.error);
      if (seconds > 0) restart(seconds);
    }
  };

  const onNumber = flow.step === 'number';
  return (
    <AccountPage
      title={title}
      error={onNumber ? flow.sendError : (confirm.error ?? flow.sendError)}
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
              label: confirmWait > 0 ? `Espera ${confirmWait} s` : 'Continuar',
              onPress: () => void submit(),
              loading: confirm.busy,
              disabled: confirmWait > 0,
              testID: 'phone-continue',
            }
      }
      testID="phone-method-screen"
    >
      {onNumber ? (
        <NumberStep flow={flow} regions={providers.phoneRegions} />
      ) : (
        <CodeStep
          flow={{
            ...flow,
            changeNumber: () => {
              confirm.setError(null);
              flow.changeNumber();
            },
            resend: () => {
              confirm.setError(null);
              return flow.resend();
            },
          }}
        />
      )}
    </AccountPage>
  );
}
