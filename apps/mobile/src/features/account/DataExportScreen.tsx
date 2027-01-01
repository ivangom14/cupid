import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Card, PasswordField } from '@/components';
import { spacing } from '@/design';
import { useSubmit } from '@/features/auth/useSubmit';
import { useAuth } from '@/session/authContext';

import { AccountPage } from './AccountPage';
import { canSaveExport, saveExport } from './saveExport';

/** Descargar mis datos (`/account/export`), con la misma confirmación que la eliminación. */
export function DataExportScreen() {
  const { account, exportData } = useAuth();
  const { busy, error, run } = useSubmit();
  const [password, setPassword] = useState('');
  const [attempted, setAttempted] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const usesPassword = !!account?.methods.password;
  const supported = canSaveExport();

  const submit = async () => {
    setAttempted(true);
    setSaved(null);
    if (usesPassword && !password) return;
    let name = '';
    const result = await run(async () => {
      name = saveExport(await exportData(usesPassword ? password : null));
    });
    if (!result.ok) return;
    setSaved(name);
    setPassword('');
    setAttempted(false);
  };

  return (
    <AccountPage
      title="Descargar mis datos"
      error={error}
      primary={
        supported
          ? {
              label: 'Descargar mis datos',
              onPress: () => void submit(),
              loading: busy,
              testID: 'export-submit',
            }
          : undefined
      }
      testID="export-screen"
    >
      <Card style={styles.card}>
        <AppText variant="body">
          Recibirás un archivo JSON con una copia de tus datos: cuenta, perfil, actividad y lo que
          has aceptado. Puede contener información personal: guárdalo en un lugar seguro.
        </AppText>
        <AppText variant="caption" tone="muted">
          Puedes descargar hasta 3 copias cada 24 horas.
        </AppText>
      </Card>
      {!supported ? (
        <AppText variant="body" testID="export-web-only">
          La descarga está disponible desde la versión web de cupii: entra con tu cuenta desde un
          navegador y vuelve a esta pantalla.
        </AppText>
      ) : usesPassword ? (
        <View>
          <PasswordField
            label="Confirma con tu contraseña"
            purpose="current"
            value={password}
            onChangeText={setPassword}
            error={attempted && !password ? 'Escribe tu contraseña para confirmar.' : null}
            testID="export-password"
          />
        </View>
      ) : (
        <AppText variant="caption" tone="muted">
          Tu cuenta no usa contraseña. Si hace mucho que iniciaste sesión, te pediremos que vuelvas
          a entrar antes de descargar.
        </AppText>
      )}
      {saved ? (
        <AppText variant="bodyStrong" accessibilityRole="alert" testID="export-done">
          Descarga iniciada: {saved}
        </AppText>
      ) : null}
    </AccountPage>
  );
}

const styles = StyleSheet.create({ card: { gap: spacing.sm } });
