import { Redirect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, FlechazoMark, Icon, Screen, type IconName } from '@/components';
import { colors, radii, spacing, verdictColors } from '@/design';
import { firstAllowedTab } from '@/domain';
import { useSession } from '@/session/SessionProvider';

import { SwipeDemo, type DemoDecision } from './SwipeDemo';

interface Step {
  title: string;
  body: string;
  highlight?: DemoDecision;
}

export const TUTORIAL_STEPS: readonly Step[] = [
  {
    title: '¿Crees que encajan?',
    body: 'Verás a dos personas. Arrastra la tarjeta a la derecha si crees que encajan: ¡Flechazo!',
    highlight: 'fit',
  },
  {
    title: 'Y si no, a la izquierda',
    body: 'Si no ves la chispa, arrastra a la izquierda: No encajan. Sin dramas, es solo tu opinión.',
    highlight: 'no_fit',
  },
  {
    title: 'Tú llevas el control',
    body: 'Además de arrastrar, siempre tienes estos botones. Si te equivocas, deshaz tu última respuesta.',
  },
];

const HELP_ROWS: readonly {
  icon: IconName | 'flechazo';
  bg: string;
  fg: string;
  title: string;
  text: string;
}[] = [
  {
    icon: 'flechazo',
    bg: verdictColors.fit.solid,
    fg: colors.ink,
    title: '¡Flechazo!',
    text: 'Creo que encajan: es una recomendación tuya, no un match.',
  },
  {
    icon: 'close',
    bg: colors.border,
    fg: colors.inkMuted,
    title: 'No encajan',
    text: 'No veo la chispa.',
  },
  {
    icon: 'arrow-undo',
    bg: colors.primarySoft,
    fg: colors.primary,
    title: 'Deshacer',
    text: 'Corrige tu última respuesta.',
  },
];

const ROW_ICON = spacing.xl + spacing.xs;

const FEEDBACK: Record<DemoDecision, string> = {
  fit: '¡Flechazo! Así dices «creo que encajan».',
  no_fit: 'No encajan. Así dices «no veo la chispa».',
};

export function SwipeTutorial() {
  const router = useRouter();
  const { ready, roles, markOnboardingSeen } = useSession();
  const [step, setStep] = useState(0);
  const [feedback, setFeedback] = useState<string | null>(null);

  const finish = useCallback(async () => {
    await markOnboardingSeen();
    router.replace(`/${firstAllowedTab(roles)}`);
  }, [markOnboardingSeen, router, roles]);

  if (ready && roles.length === 0) return <Redirect href="/welcome" />;
  if (ready && !roles.includes('cupid')) return <Redirect href={`/${firstAllowedTab(roles)}`} />;

  const current = TUTORIAL_STEPS[step] ?? TUTORIAL_STEPS[0];
  if (!current) return null;
  const last = step === TUTORIAL_STEPS.length - 1;
  const goNext = () => {
    if (last) void finish();
    else {
      setFeedback(null);
      setStep(step + 1);
    }
  };

  return (
    <Screen
      testID="swipe-tutorial"
      footer={
        <Button
          label={last ? 'Empezar' : 'Siguiente'}
          size="lg"
          onPress={goNext}
          testID="tutorial-next"
        />
      }
    >
      <View style={styles.top}>
        <View
          style={styles.dots}
          accessibilityLabel={`Paso ${step + 1} de ${TUTORIAL_STEPS.length}`}
          accessible
        >
          {TUTORIAL_STEPS.map((_, i) => (
            <View key={i} style={[styles.dot, i === step && styles.dotActive]} />
          ))}
        </View>
        <Button
          label="Omitir"
          variant="ghost"
          onPress={() => void finish()}
          testID="tutorial-skip"
        />
      </View>

      <View style={styles.copy}>
        <AppText variant="h1" accessibilityRole="header">
          {current.title}
        </AppText>
        <AppText tone="muted">{current.body}</AppText>
      </View>

      {last ? (
        <View style={styles.rows}>
          {HELP_ROWS.map((r) => (
            <View
              key={r.title}
              style={styles.row}
              accessible
              accessibilityLabel={`${r.title}: ${r.text}`}
            >
              <View style={[styles.rowIcon, { backgroundColor: r.bg }]}>
                {r.icon === 'flechazo' ? (
                  <FlechazoMark size={ROW_ICON} color={r.fg} accentColor={colors.onPrimary} />
                ) : (
                  <Icon name={r.icon} size={ROW_ICON} color={r.fg} />
                )}
              </View>
              <View style={styles.rowText}>
                <AppText variant="bodyStrong">{r.title}</AppText>
                <AppText variant="caption" tone="muted">
                  {r.text}
                </AppText>
              </View>
            </View>
          ))}
        </View>
      ) : (
        <>
          <SwipeDemo highlight={current.highlight} onDecision={(d) => setFeedback(FEEDBACK[d])} />
          <View accessibilityLiveRegion="polite" style={styles.feedback}>
            {feedback ? (
              <AppText variant="bodyStrong" tone="primary" style={styles.center}>
                {feedback}
              </AppText>
            ) : null}
          </View>
        </>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  top: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  dots: { flexDirection: 'row', gap: spacing.xs + 2 },
  dot: { width: 8, height: 8, borderRadius: radii.pill, backgroundColor: colors.primaryLine },
  dotActive: { width: 24, backgroundColor: colors.primary },
  copy: { gap: spacing.sm },
  center: { textAlign: 'center' },
  feedback: { minHeight: 44, justifyContent: 'center' },
  rows: { gap: spacing.sm },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.md,
  },
  rowIcon: {
    width: 40,
    height: 40,
    borderRadius: radii.pill,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rowText: { flex: 1 },
});
