import { useRouter } from 'expo-router';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, ConnectorMark, Screen } from '@/components';
import { spacing } from '@/design';
import { SUSPENDED_TITLE } from '@/domain/safety';
import { useAuth } from '@/session/authContext';

import { useSafetyStatus } from './hooks';

/**
 * Cuenta suspendida (403 `account_suspended`): explica con calma, sin acusar, y deja las vías que el
 * servidor sí permite: medidas y apelación, Centro de seguridad, cuenta (incluida la eliminación) y
 * cerrar sesión.
 */
export function SuspendedScreen() {
  const router = useRouter();
  const { signOut } = useAuth();
  return (
    <Screen
      testID="suspended-screen"
      footer={
        <Button
          label="Ver mis medidas y apelar"
          size="lg"
          onPress={() => router.push('/safety/measures')}
          testID="suspended-measures"
        />
      }
    >
      <View style={styles.hero}>
        <ConnectorMark size={72} />
        <AppText variant="h1" style={styles.center} accessibilityRole="header">
          {SUSPENDED_TITLE}
        </AppText>
        <AppText tone="muted" style={styles.center}>
          Mientras la medida esté activa no puedes usar cupii. Puedes ver qué ha ocurrido y, si
          crees que es un error, apelar.
        </AppText>
      </View>
      <View style={styles.list}>
        <Button
          label="Centro de seguridad"
          variant="secondary"
          icon="shield-checkmark-outline"
          onPress={() => router.push('/safety')}
          testID="suspended-center"
        />
        <Button
          label="Mi cuenta y mis datos"
          variant="secondary"
          onPress={() => router.push('/account')}
          testID="suspended-account"
        />
        <Button
          label="Cerrar sesión"
          variant="soft"
          onPress={() => void signOut().then(() => router.replace('/'))}
          testID="suspended-sign-out"
        />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  hero: { alignItems: 'center', gap: spacing.md, paddingTop: spacing.xl },
  center: { textAlign: 'center' },
  list: { gap: spacing.md },
});

/**
 * Deja pasar a la app salvo que el servidor diga que la cuenta está suspendida. Si el estado aún no
 * ha llegado (o falla), no bloquea: cualquier 403 `account_suspended` posterior lo activa.
 */
export function SuspensionGuard({ children }: { children: ReactNode }) {
  const status = useSafetyStatus();
  if (status.data?.suspended) return <SuspendedScreen />;
  return <>{children}</>;
}
