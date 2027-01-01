import { Redirect, useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, FieldErrorText, LoadingState, PasswordField } from '@/components';
import { spacing } from '@/design';
import { useSubmit } from '@/features/auth/useSubmit';
import { useAuth } from '@/session/authContext';

import { AccountPage } from './AccountPage';

const DELETED = [
  'Tu perfil, tus fotos, tus preferencias y tus métodos de acceso (correo, teléfono, contraseña e identidades vinculadas), además de tu fecha de nacimiento.',
  'Tus conversaciones, también para la otra persona.',
  'Tus conexiones terminan y tus recomendaciones se cierran.',
  'Se cierran todas tus sesiones y se borran los datos de esta cuenta guardados en este dispositivo.',
];

const KEPT = [
  'Tus votos como Cupido quedan anonimizados.',
  'Las denuncias que hayas hecho se conservan sin tu identidad.',
  'Por seguridad y obligaciones legales: registros de moderación (casos, medidas y pruebas de denuncias), la prueba de lo que aceptaste, el historial anonimizado y eventos de seguridad sin datos personales (180 días).',
  'Solo si tienes una suspensión en vigor: un identificador seudonimizado de tu correo o acceso para evitar que se eluda.',
  'Las copias de seguridad pueden conservar datos durante un tiempo.',
];

/** Eliminar la cuenta (`/account/delete`), con confirmación por contraseña. */
export function DeleteAccountScreen() {
  const { status, account, deleteAccount, deletion } = useAuth();
  const { busy, error, run } = useSubmit();
  const router = useRouter();
  const [password, setPassword] = useState('');
  const [attempted, setAttempted] = useState(false);
  const usesPassword = !!account?.methods.password;

  const submit = async () => {
    setAttempted(true);
    if (usesPassword && !password) return;
    await run(() => deleteAccount(usesPassword ? password : null));
  };

  // La confirmación sobrevive al cierre de la sesión local (la cuenta ya no existe).
  if (deletion) return <DeletedConfirmation />;
  if (status === 'loading') return <LoadingState />;
  if (status !== 'signedIn') return <Redirect href="/" />;

  return (
    <AccountPage
      title="Eliminar cuenta"
      error={error}
      primary={{
        label: 'Eliminar cuenta para siempre',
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
        {DELETED.map((line) => (
          <AppText key={line} variant="body">
            • {line}
          </AppText>
        ))}
        <AppText variant="title" accessibilityRole="header">
          Qué se conserva
        </AppText>
        {KEPT.map((line) => (
          <AppText key={line} variant="body">
            • {line}
          </AppText>
        ))}
        <AppText variant="bodyStrong">No se puede deshacer.</AppText>
      </Card>
      <AppText variant="caption" tone="muted">
        Sin la app también puedes eliminar tu cuenta en la página web /cuenta/eliminar/ de cupii.
      </AppText>
      <Button
        label="Descargar mis datos antes"
        variant="ghost"
        onPress={() => router.push('/account/export')}
        testID="delete-export-first"
      />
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

function DeletedConfirmation() {
  const router = useRouter();
  const { deletion, getDeletionStatus, clearDeletion } = useAuth();
  const { busy, error, run } = useSubmit();
  const [pending, setPending] = useState(!!deletion?.storageCleanupPending);
  if (!deletion) return null;

  const check = () =>
    void run(async () => {
      setPending((await getDeletionStatus(deletion.receiptToken)) === 'storage_pending');
    });

  return (
    <AccountPage
      title="Cuenta eliminada"
      primary={{
        label: 'Entendido',
        onPress: () => {
          clearDeletion?.();
          router.replace('/');
        },
        testID: 'delete-done',
      }}
      testID="delete-done-screen"
    >
      <AppText variant="body" testID="delete-done-message">
        {pending
          ? 'Tu cuenta se ha eliminado. Tus fotos todavía se están borrando del almacenamiento; suele tardar unos minutos.'
          : 'Tu cuenta se ha eliminado por completo según lo descrito.'}
      </AppText>
      <AppText variant="caption" tone="muted">
        Este comprobante permite consultar el estado durante 30 días en /cuenta/eliminar/. Guárdalo
        si lo quieres: no volverá a mostrarse.
      </AppText>
      <AppText variant="bodyStrong" selectable testID="delete-receipt">
        {deletion.receiptToken}
      </AppText>
      {pending ? (
        <>
          <Button
            label="Comprobar de nuevo"
            variant="secondary"
            loading={busy}
            onPress={check}
            testID="delete-check"
          />
          <FieldErrorText message={error} testID="delete-check-error" />
        </>
      ) : null}
    </AccountPage>
  );
}

const styles = StyleSheet.create({ card: { gap: spacing.sm }, form: { gap: spacing.md } });
