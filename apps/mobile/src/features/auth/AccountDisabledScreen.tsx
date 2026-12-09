import { useRouter } from 'expo-router';
import { View } from 'react-native';

import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';

/** Cuenta deshabilitada (`/auth/disabled`). */
export function AccountDisabledScreen() {
  const router = useRouter();
  const { signOut } = useAuth();
  return (
    <AuthScreen
      title="Cuenta deshabilitada"
      subtitle="Esta cuenta está deshabilitada y no puede usarse. Si crees que es un error, ponte en contacto con el soporte de cupii."
      primary={{
        label: 'Usar otra cuenta',
        onPress: () => void signOut().then(() => router.replace('/')),
        testID: 'disabled-signout',
      }}
      testID="disabled-screen"
    >
      <View />
    </AuthScreen>
  );
}
