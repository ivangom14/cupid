import { useState } from 'react';
import { View } from 'react-native';

import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';

/** No se ha podido comprobar la sesión (`/auth/offline`): sin red o servidor caído. */
export function OfflineScreen() {
  const { retrySession, signOut } = useAuth();
  const [busy, setBusy] = useState(false);
  const retry = () => {
    setBusy(true);
    void Promise.resolve(retrySession?.()).finally(() => setBusy(false));
  };
  return (
    <AuthScreen
      title="Sin conexión"
      subtitle="No hemos podido comprobar tu sesión. No la has perdido: lo reintentaremos en cuanto haya conexión."
      primary={{ label: 'Reintentar', onPress: retry, loading: busy, testID: 'offline-retry' }}
      secondary={[
        {
          label: 'Cerrar sesión en este dispositivo',
          onPress: () => void signOut(),
          testID: 'offline-signout',
        },
      ]}
      testID="offline-screen"
    >
      <View />
    </AuthScreen>
  );
}
