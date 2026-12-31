import { StyleSheet, View } from 'react-native';

import { AppText, Button } from '@/components';
import { spacing } from '@/design';
import { CODE_LENGTH } from '@/domain/auth';

import { CodeField } from './CodeField';
import { CountryPicker } from './CountryPicker';
import { PhoneNumberField } from './PhoneNumberField';
import type { PhoneFlow } from './usePhoneFlow';

/** Paso 1: país y número. */
export function NumberStep({
  flow,
  regions,
}: {
  flow: PhoneFlow;
  regions: readonly string[] | undefined;
}) {
  return (
    <View style={styles.form}>
      <CountryPicker value={flow.region} regions={regions} onChange={flow.setRegion} />
      <PhoneNumberField value={flow.phone} onChange={flow.setPhone} error={flow.numberError} />
      <AppText variant="caption" tone="muted">
        Te enviaremos un SMS con un código. Pueden aplicarse las tarifas de tu operadora.
      </AppText>
    </View>
  );
}

/** Paso 2: código recibido, reenvío con cuenta atrás y vuelta al número. */
export function CodeStep({ flow }: { flow: PhoneFlow }) {
  return (
    <View style={styles.form}>
      <AppText variant="body" testID="phone-sent-to">
        {`Introduce el código de ${CODE_LENGTH} dígitos enviado a ${flow.masked}.`}
      </AppText>
      <CodeField value={flow.code} onChange={flow.setCode} attempted={flow.codeAttempted} />
      <Button
        label={flow.wait > 0 ? `Reenviar código en ${flow.wait} s` : 'Reenviar código'}
        variant="secondary"
        disabled={flow.wait > 0}
        loading={flow.sending}
        onPress={() => void flow.resend()}
        testID="phone-resend"
      />
      <Button
        label="Cambiar número"
        variant="ghost"
        onPress={flow.changeNumber}
        testID="phone-change"
      />
      {flow.notice ? (
        <AppText
          variant="caption"
          tone="muted"
          accessibilityLiveRegion="polite"
          testID="phone-notice"
        >
          {flow.notice}
        </AppText>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({ form: { gap: spacing.md } });
