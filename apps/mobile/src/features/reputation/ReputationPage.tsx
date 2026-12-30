import { useRouter } from 'expo-router';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, DemoBadge, EmptyState, Screen } from '@/components';
import { spacing } from '@/design';
import { ReputationError } from '@/domain/reputation';
import { NotificationBell } from '@/features/notifications/NotificationBell';

interface Props {
  title: string;
  children: ReactNode;
  /** Acciones principales fijas (visibles a 320×568). */
  footer?: ReactNode;
  /** `false` cuando el contenido trae su propia lista. */
  scroll?: boolean;
  testID?: string;
  /** Pantalla raíz de una pestaña: sin «Atrás». */
  inTab?: boolean;
  /** Acciones junto al título (p. ej. «Ajustes de Logros»). */
  actions?: ReactNode;
}

/** Marco de las pantallas de reputación: volver, título y pie fijo. */
export function ReputationPage({ title, children, footer, scroll, testID, inTab, actions }: Props) {
  const router = useRouter();
  const back = () => (router.canGoBack() ? router.back() : router.replace('/reputation'));
  return (
    <Screen
      testID={testID}
      footer={footer}
      scroll={scroll}
      header={
        <View style={styles.header}>
          {inTab ? null : (
            <View style={styles.row}>
              <Button
                label="Atrás"
                variant="ghost"
                icon="chevron-back"
                onPress={back}
                testID="reputation-back"
              />
              <DemoBadge />
            </View>
          )}
          <View style={styles.titleRow}>
            <AppText variant="h1" accessibilityRole="header" style={styles.title}>
              {title}
            </AppText>
            {actions}
            {inTab ? <NotificationBell /> : null}
          </View>
        </View>
      }
    >
      {children}
    </Screen>
  );
}

/** La demo no tiene resultados reales: no se inventa reputación ni clasificación. */
export function AccountsOnly() {
  return (
    <EmptyState
      title="La reputación es de las cuentas"
      message="En el modo demo no hay resultados reales, así que no mostramos niveles ni clasificación."
    />
  );
}

export const isCupidRoleError = (error: unknown) =>
  error instanceof ReputationError && error.code === 'cupid_role_required';

export function CupidRoleNeeded() {
  const router = useRouter();
  return (
    <EmptyState
      title="Activa Cupido para ver esto"
      message="La reputación es de quienes recomiendan. Puedes activar Cupido en tu perfil."
      actionLabel="Ir a mi perfil"
      onAction={() => router.replace('/profile')}
    />
  );
}

const styles = StyleSheet.create({
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  title: { flex: 1 },
  header: { gap: spacing.xs },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
});
