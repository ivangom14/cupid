import { useRouter } from 'expo-router';
import { View } from 'react-native';

import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';

/** Sesión caducada o cerrada por el servidor (`/auth/expired`). */
export function SessionExpiredScreen() {
  const router = useRouter();
  const { signOut } = useAuth();
  return (
    <AuthScreen
      title="Tu sesión ha caducado"
      subtitle="Por seguridad hay que volver a iniciar sesión. No se ha perdido nada de tu cuenta."
      primary={{
        label: 'Iniciar sesión',
        onPress: () => router.replace('/auth/login'),
        testID: 'expired-login',
      }}
      secondary={[
        {
          label: 'Salir',
          onPress: () => void signOut().then(() => router.replace('/')),
          testID: 'expired-signout',
        },
      ]}
      testID="expired-screen"
    >
      <View />
    </AuthScreen>
  );
}
