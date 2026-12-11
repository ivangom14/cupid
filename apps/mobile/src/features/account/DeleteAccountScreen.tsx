import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Card, PasswordField } from '@/components';
import { spacing } from '@/design';
import { useAuth } from '@/session/authContext';
import { useSubmit } from '@/features/auth/useSubmit';

import { AccountPage } from './AccountPage';

/** Eliminar la cuenta (`/account/delete`), con confirmación por contraseña. */
export function DeleteAccountScreen() {
  const router = useRouter();
  const { account, deleteAccount } = useAuth();
  const { busy, error, run } = useSubmit();
  const [password, setPassword] = useState('');
  const [attempted, setAttempted] = useState(false);
  // Tras eliminar, si las fotos aún se están borrando del almacenamiento, se dice (no «todo borrado»).
  const [cleanupPending, setCleanupPending] = useState(false);
  const usesPassword = !!account?.methods.password;

  const submit = async () => {
    setAttempted(true);
    if (usesPassword && !password) return;
    let pending = false;
    const result = await run(async () => {
      pending = (await deleteAccount(usesPassword ? password : null)).storageCleanupPending;
    });
    if (!result.ok) return;
    if (pending) setCleanupPending(true);
    else router.replace('/');
  };

  if (cleanupPending) {
    return (
      <AccountPage
        title="Cuenta eliminada"
        primary={{ label: 'Entendido', onPress: () => router.replace('/'), testID: 'delete-done' }}
        testID="delete-done-screen"
      >
        <AppText variant="body" testID="delete-done-message">
          Tu cuenta se ha eliminado. Tus fotos se borrarán del almacenamiento en unos minutos.
        </AppText>
      </AccountPage>
    );
  }

  return (
    <AccountPage
      title="Eliminar cuenta"
      error={error}
      primary={{
        label: 'Eliminar mi cuenta para siempre',
        variant: 'danger',
        onPress: () => void submit(),
        loading: busy,
        testID: 'delete-submit',
      }}
      testID="delete-screen"
    >
      <Card style={styles.card} testID="delete-info">
        <AppText variant="title" accessibilityRole="header">
          Qué se borra
        </AppText>
        <AppText variant="body">
          Se cierran todas tus sesiones y se borran tu correo, tu contraseña, tus métodos de acceso
          vinculados, tu fecha de nacimiento, tu perfil, tus preferencias, tus fotos y los códigos
          pendientes. También se borran los datos de esta cuenta guardados en este dispositivo.
        </AppText>
        <AppText variant="title" accessibilityRole="header">
          Qué se conserva
        </AppText>
        <AppText variant="body">
          Un registro sin datos personales de que la cuenta existió, el historial de lo que
          aceptaste (como prueba legal) y eventos de seguridad sin datos personales durante 180
          días.
        </AppText>
        <AppText variant="bodyStrong">No se puede deshacer.</AppText>
      </Card>
      {usesPassword ? (
        <View style={styles.form}>
          <PasswordField
            label="Confirma con tu contraseña"
            purpose="current"
            value={password}
            onChangeText={setPassword}
            error={attempted && !password ? 'Escribe tu contraseña para confirmar.' : null}
            testID="delete-password"
          />
        </View>
      ) : (
        <AppText variant="caption" tone="muted">
          Tu cuenta no usa contraseña. Si hace mucho que iniciaste sesión, te pediremos que vuelvas
          a entrar antes de eliminarla.
        </AppText>
      )}
    </AccountPage>
  );
}

const styles = StyleSheet.create({ card: { gap: spacing.sm }, form: { gap: spacing.md } });
