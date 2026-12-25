import { useRouter } from 'expo-router';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, EmptyState, Screen } from '@/components';
import { spacing } from '@/design';

interface Props {
  title: string;
  children: ReactNode;
  footer?: ReactNode;
  scroll?: boolean;
  testID?: string;
  /** Ruta a la que volver si no hay historial. */
  fallback?: '/notifications' | '/profile';
}

/** Marco del centro y de las preferencias: volver, título y pie fijo. */
export function NotificationsPage({
  title,
  children,
  footer,
  scroll,
  testID,
  fallback = '/profile',
}: Props) {
  const router = useRouter();
  return (
    <Screen
      testID={testID}
      footer={footer}
      scroll={scroll}
      header={
        <View style={styles.header}>
          <View style={styles.row}>
            <Button
              label="Atrás"
              variant="ghost"
              icon="chevron-back"
              onPress={() => (router.canGoBack() ? router.back() : router.replace(fallback))}
              testID="notifications-back"
            />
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

export function NotificationsAccountsOnly() {
  return (
    <EmptyState
      title="Las notificaciones son de las cuentas"
      message="En el modo demo no hay actividad real, así que no hay nada que avisarte."
    />
  );
}

const styles = StyleSheet.create({
  header: { gap: spacing.xs },
  row: { flexDirection: 'row' },
});
