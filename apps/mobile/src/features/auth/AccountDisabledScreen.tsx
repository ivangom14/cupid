import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Button } from '@/components';
import { spacing } from '@/design';
import { ContactBlock, openPublicPage, WEB_DELETION_PATH } from '@/features/legal';
import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';

/** Cuenta deshabilitada (`/auth/disabled`). */
export function AccountDisabledScreen() {
  const router = useRouter();
  const { signOut } = useAuth();
  return (
    <AuthScreen
      title="Cuenta deshabilitada"
      subtitle="Esta cuenta está deshabilitada y no puede usarse. Si crees que es un error, escribe al contacto de seguridad."
      primary={{
        label: 'Usar otra cuenta',
        onPress: () => void signOut().then(() => router.replace('/')),
        testID: 'disabled-signout',
      }}
      testID="disabled-screen"
    >
      <View style={styles.block}>
        <ContactBlock />
        <AppText variant="caption" tone="muted">
          También puedes eliminar tu cuenta desde la web.
        </AppText>
        <Button
          label="Eliminar cuenta en la web"
          variant="ghost"
          onPress={() => openPublicPage(WEB_DELETION_PATH)}
          testID="disabled-web-deletion"
        />
      </View>
    </AuthScreen>
  );
}

const styles = StyleSheet.create({ block: { gap: spacing.md } });
