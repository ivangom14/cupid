import { Redirect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Screen } from '@/components';
import { spacing } from '@/design';
import { firstAllowedTab } from '@/domain';
import { useSession } from '@/session/SessionProvider';

import { SwipeDemo, type DemoDecision } from './SwipeDemo';

const FEEDBACK: Record<DemoDecision, string> = {
  fit: '¡Flechazo! Así dices «creo que encajan».',
  no_fit: 'No encajan. Así dices «no veo la chispa».',
};

/**
 * Tutorial de una sola pantalla: una tarjeta de práctica (gesto y los dos botones reales, sin
 * registrar nada) y la salida siempre a mano. «¡Flechazo!» es una recomendación, no un match.
 */
export function SwipeTutorial() {
  const router = useRouter();
  const { ready, roles, markOnboardingSeen } = useSession();
  const [feedback, setFeedback] = useState<string | null>(null);

  const finish = useCallback(async () => {
    await markOnboardingSeen();
    router.replace(`/${firstAllowedTab(roles)}`);
  }, [markOnboardingSeen, router, roles]);

  if (ready && roles.length === 0) return <Redirect href="/welcome" />;
  if (ready && !roles.includes('cupid')) return <Redirect href={`/${firstAllowedTab(roles)}`} />;

  return (
    <Screen
      testID="swipe-tutorial"
      contentStyle={styles.content}
      footer={
        <Button label="Empezar" size="lg" onPress={() => void finish()} testID="tutorial-next" />
      }
    >
      <View style={styles.top}>
        <AppText variant="h1" accessibilityRole="header" style={styles.title}>
          ¿Crees que encajan?
        </AppText>
        <Button
          label="Omitir"
          variant="ghost"
          onPress={() => void finish()}
          testID="tutorial-skip"
        />
      </View>
      <AppText tone="muted">
        Verás a dos personas. Desliza a la derecha si crees que encajan, a la izquierda si no.
        Prueba aquí: no se guarda nada.
      </AppText>
      <SwipeDemo onDecision={(d) => setFeedback(FEEDBACK[d])} />
      <View accessibilityLiveRegion="polite" style={styles.feedback}>
        {feedback ? (
          <AppText variant="bodyStrong" tone="primary" style={styles.center}>
            {feedback}
          </AppText>
        ) : null}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { gap: spacing.sm },
  top: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  title: { flex: 1 },
  center: { textAlign: 'center' },
  feedback: { minHeight: spacing.xxl, justifyContent: 'center' },
});
