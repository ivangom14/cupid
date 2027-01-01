import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components';
import { spacing } from '@/design';
import { ContactBlock } from '@/features/legal';
import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';

/** Declaración de edad bloqueada: no hay formulario ni reintento. */
export function AgeLockedScreen() {
  const router = useRouter();
  const { signOut } = useAuth();
  return (
    <AuthScreen
      title="No puedes usar cupii"
      subtitle="cupii es solo para mayores de 18 años. La declaración de edad de esta cuenta está bloqueada y no se puede volver a intentar."
      primary={{
        label: 'Eliminar cuenta',
        onPress: () => router.push('/account/delete'),
        testID: 'age-locked-delete',
      }}
      secondary={[
        {
          label: 'Cerrar sesión',
          onPress: () => void signOut().then(() => router.replace('/')),
          testID: 'age-locked-signout',
        },
      ]}
      testID="age-locked-screen"
    >
      <View style={styles.block}>
        <AppText variant="caption" tone="muted">
          Si crees que es un error, escribe al contacto de seguridad infantil o de privacidad.
        </AppText>
        <ContactBlock />
      </View>
    </AuthScreen>
  );
}

const styles = StyleSheet.create({ block: { gap: spacing.md } });
