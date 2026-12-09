import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, PasswordField, TextField } from '@/components';
import { spacing } from '@/design';
import {
  CODE_LENGTH,
  cleanCode,
  emailMessage,
  isCompleteCode,
  normalizeEmail,
  passwordMessage,
} from '@/domain/auth';
import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';
import { useSubmit } from './useSubmit';

type Step = 'email' | 'reset' | 'done';

/** Recuperar la contraseña: correo → código + contraseña nueva (`/auth/forgot`). */
export function ForgotPasswordScreen() {
  const router = useRouter();
  const { forgotPassword, resetPassword } = useAuth();
  const { busy, error, run, setError } = useSubmit();
  const [step, setStep] = useState<Step>('email');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [attempted, setAttempted] = useState(false);

  const sendCode = async () => {
    setAttempted(true);
    if (emailMessage(email)) return;
    const result = await run(() => forgotPassword(normalizeEmail(email)));
    if (result.ok) {
      setAttempted(false);
      setStep('reset');
    }
  };

  const reset = async () => {
    setAttempted(true);
    if (!isCompleteCode(code) || passwordMessage(password)) return;
    const result = await run(() => resetPassword(normalizeEmail(email), code, password));
    if (result.ok) setStep('done');
  };

  if (step === 'done') {
    return (
      <AuthScreen
        title="Contraseña actualizada"
        subtitle="Hemos cerrado tus sesiones abiertas por seguridad. Ya puedes iniciar sesión con tu contraseña nueva."
        primary={{
          label: 'Iniciar sesión',
          onPress: () => router.replace('/auth/login'),
          testID: 'done-login',
        }}
        testID="forgot-done"
      >
        <View />
      </AuthScreen>
    );
  }

  if (step === 'reset') {
    return (
      <AuthScreen
        title="Elige una contraseña nueva"
        subtitle="Si hay una cuenta con ese correo, te hemos enviado un código. Escríbelo aquí."
        error={error}
        primary={{
          label: 'Cambiar contraseña',
          onPress: () => void reset(),
          loading: busy,
          testID: 'reset-submit',
        }}
        secondary={[
          {
            label: 'Usar otro correo',
            onPress: () => {
              setError(null);
              setCode('');
              setStep('email');
            },
            testID: 'reset-back',
          },
        ]}
        testID="forgot-reset"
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
            testID="reset-code"
          />
          <PasswordField
            label="Contraseña nueva"
            purpose="new"
            value={password}
            onChangeText={setPassword}
            error={attempted ? passwordMessage(password) : null}
            helper="Entre 10 y 128 caracteres."
            testID="reset-password"
          />
          <AppText variant="caption" tone="muted">
            Al cambiarla se cerrarán todas tus sesiones.
          </AppText>
        </View>
      </AuthScreen>
    );
  }

  return (
    <AuthScreen
      title="Recupera tu contraseña"
      subtitle="Escribe tu correo y te enviaremos un código para elegir una contraseña nueva."
      error={error}
      primary={{
        label: 'Enviar código',
        onPress: () => void sendCode(),
        loading: busy,
        testID: 'forgot-submit',
      }}
      secondary={[
        { label: 'Volver', onPress: () => router.replace('/auth/login'), testID: 'forgot-back' },
      ]}
      testID="forgot-screen"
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
          testID="forgot-email"
        />
        <Button
          label="Ya tengo un código"
          variant="ghost"
          onPress={() => {
            if (!emailMessage(email)) setStep('reset');
            else setAttempted(true);
          }}
          testID="have-code"
        />
      </View>
    </AuthScreen>
  );
}

const styles = StyleSheet.create({ form: { gap: spacing.md } });
