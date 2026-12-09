import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, PasswordField } from '@/components';
import { spacing } from '@/design';
import { passwordMessage } from '@/domain/auth';
import { useAuth } from '@/session/authContext';
import { useSubmit } from '@/features/auth/useSubmit';

import { AccountPage } from './AccountPage';

/** Cambiar la contraseña (`/account/password`). */
export function ChangePasswordScreen() {
  const router = useRouter();
  const { changePassword } = useAuth();
  const { busy, error, run } = useSubmit();
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [attempted, setAttempted] = useState(false);
  const [done, setDone] = useState(false);

  const submit = async () => {
    setAttempted(true);
    if (!current || passwordMessage(next)) return;
    const result = await run(() => changePassword(current, next));
    if (result.ok) setDone(true);
  };

  if (done) {
    return (
      <AccountPage
        title="Contraseña cambiada"
        primary={{
          label: 'Listo',
          onPress: () => router.replace('/account'),
          testID: 'password-done',
        }}
        testID="password-done-screen"
      >
        <AppText variant="body" tone="muted">
          Tu contraseña se ha actualizado y hemos cerrado tus demás sesiones.
        </AppText>
      </AccountPage>
    );
  }

  return (
    <AccountPage
      title="Cambiar contraseña"
      error={error}
      primary={{
        label: 'Cambiar contraseña',
        onPress: () => void submit(),
        loading: busy,
        testID: 'password-submit',
      }}
      testID="password-screen"
    >
      <View style={styles.form}>
        <PasswordField
          label="Contraseña actual"
          purpose="current"
          value={current}
          onChangeText={setCurrent}
          error={attempted && !current ? 'Escribe tu contraseña actual.' : null}
          testID="current-password"
        />
        <PasswordField
          label="Contraseña nueva"
          purpose="new"
          value={next}
          onChangeText={setNext}
          error={attempted ? passwordMessage(next) : null}
          helper="Entre 10 y 128 caracteres. Se cerrarán tus demás sesiones."
          testID="new-password"
        />
      </View>
    </AccountPage>
  );
}

const styles = StyleSheet.create({ form: { gap: spacing.lg } });
