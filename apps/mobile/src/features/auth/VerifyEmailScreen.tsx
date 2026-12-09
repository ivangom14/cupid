import { Redirect, useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, PasswordField, TextField } from '@/components';
import { spacing } from '@/design';
import { CODE_LENGTH, cleanCode, isCompleteCode } from '@/domain/auth';
import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';
import {
  getPendingEmail,
  getPendingNotice,
  getPendingPassword,
  setPendingEmail,
} from './pendingEmail';
import { useCountdown } from './useCountdown';
import { useSubmit } from './useSubmit';

export const RESEND_SECONDS = 60;

/** Verificación del correo con un código de 6 dígitos (`/auth/verify`). */
export function VerifyEmailScreen() {
  const router = useRouter();
  const { account, verifyEmail, resendVerification, requestVerificationEmail, signOut } = useAuth();
  const email = account?.email ?? getPendingEmail();
  const [code, setCode] = useState('');
  const [attempted, setAttempted] = useState(false);
  const [notice, setNotice] = useState<string | null>(getPendingNotice);
  // La contraseña vigente solo vive en memoria; tras recargar la página hay que volver a escribirla.
  const [storedPassword] = useState(getPendingPassword);
  const [password, setPassword] = useState(storedPassword ?? '');
  const verify = useSubmit();
  const resend = useSubmit();
  // Tras registrarse el código acaba de enviarse: hay que esperar; si ya hay sesión, se puede pedir.
  const { left, restart } = useCountdown(account ? 0 : RESEND_SECONDS);

  if (!email) return <Redirect href="/auth/register" />;

  const submit = async () => {
    setAttempted(true);
    if (!isCompleteCode(code) || !password) return;
    const result = await verify.run(() => verifyEmail(email, code, password));
    if (result.ok) {
      setPendingEmail(null);
      router.replace('/');
    }
  };

  const sendAgain = async () => {
    setNotice(null);
    const result = await resend.run(() =>
      account ? requestVerificationEmail() : resendVerification(email),
    );
    if (result.ok) {
      restart(RESEND_SECONDS);
      setNotice('Si el correo es correcto, te hemos enviado un código nuevo.');
    }
  };

  const changeEmail = () => {
    setPendingEmail(null);
    router.replace('/auth/register');
  };

  const useOther = () => {
    void signOut().then(() => router.replace('/'));
  };

  return (
    <AuthScreen
      title="Verifica tu correo"
      subtitle={`Hemos enviado un código de ${CODE_LENGTH} dígitos a ${email}. Caduca en unos minutos.`}
      error={verify.error ?? resend.error}
      primary={{
        label: 'Verificar',
        onPress: () => void submit(),
        loading: verify.busy,
        testID: 'verify-submit',
      }}
      secondary={[
        account
          ? { label: 'Usar otra cuenta', onPress: useOther, testID: 'use-other' }
          : { label: 'Cambiar correo', onPress: changeEmail, testID: 'change-email' },
      ]}
      testID="verify-screen"
    >
      <View style={styles.form}>
        <TextField
          label="Código"
          value={code}
          onChangeText={(t) => setCode(cleanCode(t))}
          keyboardType="number-pad"
          autoComplete="one-time-code"
          maxLength={CODE_LENGTH}
          error={
            attempted && !isCompleteCode(code)
              ? `Escribe los ${CODE_LENGTH} dígitos del código.`
              : null
          }
          testID="verify-code"
        />
        {storedPassword === null ? (
          <PasswordField
            label="Tu contraseña"
            purpose="current"
            value={password}
            onChangeText={setPassword}
            error={attempted && !password ? 'Escribe tu contraseña para verificar.' : null}
            testID="verify-password"
          />
        ) : null}
        <Button
          label={left > 0 ? `Reenviar código en ${left} s` : 'Reenviar código'}
          variant="secondary"
          disabled={left > 0}
          loading={resend.busy}
          onPress={() => void sendAgain()}
          testID="resend-code"
        />
        {notice ? (
          <AppText
            variant="caption"
            tone="muted"
            accessibilityLiveRegion="polite"
            testID="resend-notice"
          >
            {notice}
          </AppText>
        ) : null}
        <AppText variant="caption" tone="muted">
          Si no lo encuentras, mira en la carpeta de spam.
        </AppText>
      </View>
    </AuthScreen>
  );
}

const styles = StyleSheet.create({ form: { gap: spacing.md } });
