import { Redirect, useRouter } from 'expo-router';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, DemoBadge, LoadingState, Screen } from '@/components';
import { spacing } from '@/design';
import { useAuth } from '@/session/authContext';

/**
 * Acceso a las pantallas de seguridad: cuentas con sesión y la demo. NO comprueba la suspensión:
 * una cuenta suspendida debe poder ver sus medidas, apelar y consultar el Centro de seguridad.
 */
export function SafetyGate({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  if (status === 'loading') {
    return (
      <Screen>
        <LoadingState />
      </Screen>
    );
  }
  if (status !== 'signedIn' && status !== 'demo') return <Redirect href="/" />;
  return <>{children}</>;
}

interface Props {
  title: string;
  children: ReactNode;
  /** Acciones principales fijas (visibles a 320×568). */
  footer?: ReactNode;
  /** Ruta de vuelta cuando no hay historial. */
  fallback?: '/safety' | '/profile' | '/';
  testID?: string;
}

/** Marco de las pantallas de seguridad: volver, título y pie fijo para las acciones. */
export function SafetyPage({ title, children, footer, fallback = '/safety', testID }: Props) {
  const router = useRouter();
  const back = () => (router.canGoBack() ? router.back() : router.replace(fallback));
  return (
    <Screen
      testID={testID}
      footer={footer}
      header={
        <View style={styles.header}>
          <View style={styles.row}>
            <Button
              label="Atrás"
              variant="ghost"
              icon="chevron-back"
              onPress={back}
              testID="safety-back"
            />
            <DemoBadge />
          </View>
          <AppText variant="h1" accessibilityRole="header">
            {title}
          </AppText>
        </View>
      }
    >
      {children}
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { gap: spacing.xs },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
});
