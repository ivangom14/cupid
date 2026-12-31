import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Button } from '@/components';
import { spacing } from '@/design';
import { useAuth } from '@/session/authContext';

import { AccountPage } from './AccountPage';
import { SignInMethodsSection } from './SignInMethodsSection';

/** Cuenta y seguridad (`/account`). */
export function AccountScreen() {
  const router = useRouter();
  const { account, signOut } = useAuth();
  if (!account) return null;

  const leave = () => void signOut().then(() => router.replace('/'));

  return (
    <AccountPage title="Cuenta y seguridad" testID="account-screen">
      <SignInMethodsSection account={account} />

      <View style={styles.section}>
        <AppText variant="h2" accessibilityRole="header">
          Seguridad y privacidad
        </AppText>
        <Button
          label="Sesiones activas"
          variant="secondary"
          icon="shield-checkmark-outline"
          onPress={() => router.push('/account/sessions')}
          testID="open-sessions"
        />
        <Button
          label="Privacidad y consentimientos"
          variant="secondary"
          icon="eye-outline"
          onPress={() => router.push('/account/privacy')}
          testID="open-privacy"
        />
      </View>

      <View style={styles.section}>
        <AppText variant="h2" accessibilityRole="header">
          Sesión
        </AppText>
        <Button label="Cerrar sesión" variant="soft" onPress={leave} testID="sign-out" />
        <Button
          label="Eliminar mi cuenta"
          variant="ghost"
          icon="trash-outline"
          onPress={() => router.push('/account/delete')}
          testID="open-delete"
        />
      </View>
    </AccountPage>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.md },
});
