import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, PasswordField, TextField } from '@/components';
import { spacing } from '@/design';
import { emailMessage, isCompleteCode, normalizeEmail, passwordMessage } from '@/domain/auth';
import { CodeField } from '@/features/auth/phone/CodeField';
import { retryAfter } from '@/features/auth/phone/usePhoneFlow';
import { useCountdown } from '@/features/auth/useCountdown';
import { useSubmit } from '@/features/auth/useSubmit';
import { RESEND_SECONDS } from '@/features/auth/VerifyEmailScreen';
import { useAuth } from '@/session/authContext';

import { AccountPage } from './AccountPage';

/** Añadir un correo (con contraseña si la cuenta aún no tiene) (`/account/email`). */
export function AddEmailScreen() {
  const router = useRouter();
  const { account, requestAddEmailCode, addEmail } = useAuth();
  const send = useSubmit();
  const confirm = useSubmit();
  const { left, restart } = useCountdown(0);
  const [step, setStep] = useState<'email' | 'code'>('email');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [attempted, setAttempted] = useState(false);
  const [codeAttempted, setCodeAttempted] = useState(false);
  const [done, setDone] = useState(false);
  const [needsPassword] = useState(!account?.methods.password);
  if (!account) return null;

  if (done) {
    return (
      <AccountPage
        title="Correo añadido"
        primary={{
          label: 'Listo',
          onPress: () => router.replace('/account'),
          testID: 'email-done',
        }}
        testID="email-done-screen"
      >
        <AppText variant="body" tone="muted">
          Ya puedes entrar en cupii con tu correo y tu contraseña.
        </AppText>
      </AccountPage>
    );
  }

  const request = async () => {
    confirm.setError(null);
    const result = await send.run(() => requestAddEmailCode(normalizeEmail(email)));
    if (result.ok) restart(RESEND_SECONDS);
    else {
      const seconds = retryAfter(result.error);
      if (seconds > 0) restart(seconds);
    }
    return result.ok;
  };

  const sendFirst = async () => {
    setAttempted(true);
    if (emailMessage(email) || left > 0) return;
    if (await request()) {
      setCode('');
      setCodeAttempted(false);
      setStep('code');
    }
  };

  const submit = async () => {
    setCodeAttempted(true);
    send.setError(null);
    if (!isCompleteCode(code) || (needsPassword && passwordMessage(password))) return;
    const result = await confirm.run(() =>
      addEmail(normalizeEmail(email), code, needsPassword ? password : undefined),
    );
    if (result.ok) setDone(true);
  };

  const onEmail = step === 'email';
  return (
    <AccountPage
      title="Añadir correo"
      error={onEmail ? send.error : (confirm.error ?? send.error)}
      primary={
        onEmail
          ? {
              label: left > 0 ? `Enviarme un código en ${left} s` : 'Enviarme un código',
              onPress: () => void sendFirst(),
              loading: send.busy,
              disabled: left > 0,
              testID: 'email-send',
            }
          : {
              label: 'Añadir correo',
              onPress: () => void submit(),
              loading: confirm.busy,
              testID: 'email-submit',
            }
      }
      testID="email-screen"
    >
      {onEmail ? (
        <View style={styles.form}>
          <TextField
            label="Correo electrónico"
            value={email}
            onChangeText={setEmail}
            keyboardType="email-address"
            autoCapitalize="none"
            autoComplete="email"
            error={attempted ? emailMessage(email) : null}
            testID="add-email"
          />
        </View>
      ) : (
        <View style={styles.form}>
          <AppText variant="body" testID="email-sent-notice">
            Si la dirección está disponible, te llegará un código. Mira también en la carpeta de
            spam.
          </AppText>
          <CodeField value={code} onChange={setCode} attempted={codeAttempted} />
          {needsPassword ? (
            <PasswordField
              label="Elige una contraseña"
              purpose="new"
              value={password}
              onChangeText={setPassword}
              error={codeAttempted ? passwordMessage(password) : null}
              helper="Entre 10 y 128 caracteres."
              testID="add-email-password"
            />
          ) : null}
          <Button
            label={left > 0 ? `Reenviar código en ${left} s` : 'Reenviar código'}
            variant="secondary"
            disabled={left > 0}
            loading={send.busy}
            onPress={() => void request()}
            testID="email-resend"
          />
          <Button
            label="Cambiar correo"
            variant="ghost"
            onPress={() => {
              send.setError(null);
              confirm.setError(null);
              setStep('email');
            }}
            testID="email-change"
          />
        </View>
      )}
    </AccountPage>
  );
}

const styles = StyleSheet.create({ form: { gap: spacing.md } });
