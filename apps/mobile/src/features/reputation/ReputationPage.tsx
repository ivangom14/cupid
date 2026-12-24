import { useRouter } from 'expo-router';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, DemoBadge, EmptyState, Screen } from '@/components';
import { spacing } from '@/design';
import { ReputationError } from '@/domain/reputation';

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
}

/** Marco de las pantallas de reputación: volver, título y pie fijo. */
export function ReputationPage({ title, children, footer, scroll, testID, inTab }: Props) {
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
  header: { gap: spacing.xs },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
});
