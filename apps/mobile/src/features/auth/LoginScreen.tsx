import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { Button, PasswordField, TextField } from '@/components';
import { spacing } from '@/design';
import { emailMessage, errorCode, normalizeEmail } from '@/domain/auth';

import { setPendingCredentials } from './pendingEmail';
import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';
import { useSubmit } from './useSubmit';

export const UNVERIFIED_NOTICE =
  'Tu correo aún no está verificado. Te hemos enviado un código nuevo.';

/** Iniciar sesión con correo y contraseña (`/auth/login`). */
export function LoginScreen() {
  const router = useRouter();
  const { providers, signIn, resendVerification } = useAuth();
  const { busy, error, run, setError } = useSubmit();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [attempted, setAttempted] = useState(false);

  const submit = async () => {
    setAttempted(true);
    if (emailMessage(email) || !password) return;
    const clean = normalizeEmail(email);
    const result = await run(() => signIn(clean, password));
    if (result.ok) {
      router.replace('/');
    } else if (errorCode(result.error) === 'email_not_verified') {
      // Correo sin verificar: no hay sesión; se envía un código nuevo y se verifica con la misma contraseña.
      setPendingCredentials(clean, password, UNVERIFIED_NOTICE);
      const sent = await run(() => resendVerification(clean));
      if (sent.ok) {
        setError(null);
        router.replace('/auth/verify');
      }
    }
  };

  return (
    <AuthScreen
      title="Iniciar sesión"
      error={error}
      primary={{
        label: 'Iniciar sesión',
        onPress: () => void submit(),
        loading: busy,
        testID: 'login-submit',
      }}
      secondary={[
        {
          label: 'Crear cuenta',
          onPress: () => router.replace('/auth/register'),
          testID: 'to-register',
        },
      ]}
      testID="login-screen"
    >
      <View style={styles.form}>
        <TextField
          label="Correo electrónico"
          value={email}
          onChangeText={setEmail}
          error={attempted ? emailMessage(email) : null}
          keyboardType="email-address"
          autoCapitalize="none"
          autoComplete="email"
          testID="login-email"
        />
        <PasswordField
          label="Contraseña"
          purpose="current"
          value={password}
          onChangeText={setPassword}
          error={attempted && !password ? 'Escribe tu contraseña.' : null}
          onSubmitEditing={() => void submit()}
          testID="login-password"
        />
        <Button
          label="¿Has olvidado tu contraseña?"
          variant="ghost"
          onPress={() => router.push('/auth/forgot')}
          testID="to-forgot"
        />
        {providers.phone ? (
          <Button
            label="Entrar con tu teléfono"
            variant="ghost"
            onPress={() => router.push('/auth/phone')}
            testID="to-phone"
          />
        ) : null}
      </View>
    </AuthScreen>
  );
}

const styles = StyleSheet.create({ form: { gap: spacing.md } });
