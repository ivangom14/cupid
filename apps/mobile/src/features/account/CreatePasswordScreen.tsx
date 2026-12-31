import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, PasswordField } from '@/components';
import { spacing } from '@/design';
import { errorCode, passwordMessage } from '@/domain/auth';
import { useSubmit } from '@/features/auth/useSubmit';
import { useAuth } from '@/session/authContext';

import { AccountPage } from './AccountPage';

const ERRORS: Partial<Record<string, string>> = {
  reauthentication_required:
    'Por seguridad, vuelve a iniciar sesión y crea la contraseña en los 10 minutos siguientes.',
  email_not_verified: 'Primero verifica tu correo y después crea la contraseña.',
};

/** Primera contraseña de una cuenta de Apple/Google (`/account/create-password`). */
export function CreatePasswordScreen() {
  const router = useRouter();
  const { account, setPassword } = useAuth();
  const { busy, error, setError, run } = useSubmit();
  const [next, setNext] = useState('');
  const [again, setAgain] = useState('');
  const [attempted, setAttempted] = useState(false);
  const [done, setDone] = useState(false);
  if (!account) return null;

  const mismatch = next !== again ? 'Las contraseñas no coinciden.' : null;

  const submit = async () => {
    setAttempted(true);
    if (passwordMessage(next) || mismatch) return;
    const result = await run(() => setPassword(next));
    if (result.ok) setDone(true);
    else {
      const specific = ERRORS[errorCode(result.error) ?? ''];
      if (specific) setError(specific);
    }
  };

  if (done) {
    return (
      <AccountPage
        title="Contraseña creada"
        primary={{
          label: 'Listo',
          onPress: () => router.replace('/account'),
          testID: 'create-password-done',
        }}
        testID="create-password-done-screen"
      >
        <AppText variant="body" tone="muted">
          Contraseña creada: ya puedes entrar con tu correo
        </AppText>
      </AccountPage>
    );
  }

  return (
    <AccountPage
      title="Crear contraseña"
      error={error}
      primary={{
        label: 'Crear contraseña',
        onPress: () => void submit(),
        loading: busy,
        testID: 'create-password-submit',
      }}
      testID="create-password-screen"
    >
      <View style={styles.form}>
        <AppText variant="body" tone="muted">
          {`Podrás entrar con ${account.email ?? 'tu correo'} y esta contraseña.`}
        </AppText>
        <PasswordField
          label="Contraseña nueva"
          purpose="new"
          value={next}
          onChangeText={setNext}
          error={attempted ? passwordMessage(next) : null}
          helper="Entre 10 y 128 caracteres."
          testID="create-password-new"
        />
        <PasswordField
          label="Repite la contraseña"
          purpose="new"
          value={again}
          onChangeText={setAgain}
          error={attempted ? mismatch : null}
          testID="create-password-again"
        />
      </View>
    </AccountPage>
  );
}

const styles = StyleSheet.create({ form: { gap: spacing.lg } });
