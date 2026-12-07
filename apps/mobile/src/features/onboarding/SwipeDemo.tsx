import { useCallback, useState } from 'react';
import { Platform, StyleSheet, useWindowDimensions, View, type ViewStyle } from 'react-native';
import { GestureDetector, usePanGesture } from 'react-native-gesture-handler';
import Animated, {
  Extrapolation,
  interpolate,
  useAnimatedStyle,
  useSharedValue,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';

import {
  AppText,
  Card,
  ConnectorMark,
  FlechazoMark,
  IconButton,
  Portrait,
  SimulatedTag,
} from '@/components';
import { colors, motion, radii, spacing, verdictColors } from '@/design';
import { haptic } from '@/lib/haptics';
import { useReducedMotion } from '@/lib/motion';

import { DEMO_PEOPLE } from './demoProfiles';

export type DemoDecision = 'fit' | 'no_fit';

interface Props {
  onDecision: (decision: DemoDecision) => void;
  /** Botón que se resalta como sugerencia en este paso. */
  highlight?: DemoDecision;
}

const MARK_SIZE = spacing.xxxl + spacing.xs;
const touchAction = Platform.select({ web: { touchAction: 'pan-y' } as ViewStyle });

/** Tarjeta de demostración arrastrable. Gesto y botones llaman a la misma función de decisión. */
export function SwipeDemo({ onDecision, highlight }: Props) {
  const reduced = useReducedMotion();
  const { width } = useWindowDimensions();
  const cardW = Math.min(width - spacing.lg * 2, 340);
  const threshold = cardW * motion.swipe.thresholdRatio;
  const x = useSharedValue(0);
  const appear = useSharedValue(1);
  const [busy, setBusy] = useState(false);

  const settle = useCallback(
    (decision: DemoDecision) => {
      haptic(decision === 'fit' ? 'success' : 'light');
      onDecision(decision);
      x.set(0);
      appear.set(0);
      appear.set(withTiming(1, { duration: reduced ? 0 : motion.base }));
      setBusy(false);
    },
    [onDecision, x, appear, reduced],
  );

  const fly = useCallback(
    (decision: DemoDecision) => {
      if (busy) return;
      setBusy(true);
      x.set(
        withTiming(
          decision === 'fit' ? cardW * 1.4 : -cardW * 1.4,
          { duration: reduced ? 0 : motion.swipe.exitDuration },
          (done) => {
            if (done) scheduleOnRN(settle, decision);
          },
        ),
      );
    },
    [busy, cardW, reduced, settle, x],
  );

  const pan = usePanGesture({
    activeOffsetX: [-12, 12],
    onUpdate: (e) => {
      'worklet';
      x.set(e.translationX);
    },
    onDeactivate: (e) => {
      'worklet';
      const far = cardW * 1.4;
      const dur = reduced ? 0 : motion.swipe.exitDuration;
      if (e.translationX > threshold || e.velocityX > motion.swipe.velocityThreshold) {
        x.set(
          withTiming(far, { duration: dur }, (d) => {
            if (d) scheduleOnRN(settle, 'fit');
          }),
        );
      } else if (e.translationX < -threshold || e.velocityX < -motion.swipe.velocityThreshold) {
        x.set(
          withTiming(-far, { duration: dur }, (d) => {
            if (d) scheduleOnRN(settle, 'no_fit');
          }),
        );
      } else {
        x.set(withSpring(0, motion.spring));
      }
    },
  });

  const cardStyle = useAnimatedStyle(() => ({
    opacity: appear.value,
    transform: [
      { translateX: x.value },
      {
        rotate: `${
          reduced
            ? 0
            : interpolate(
                x.value,
                [-cardW, cardW],
                [-motion.swipe.maxRotationDeg, motion.swipe.maxRotationDeg],
              )
        }deg`,
      },
    ],
  }));
  const fitStamp = useAnimatedStyle(() => ({
    opacity: interpolate(x.value, [0, threshold], [0, 1], Extrapolation.CLAMP),
  }));
  const noFitStamp = useAnimatedStyle(() => ({
    opacity: interpolate(x.value, [-threshold, 0], [1, 0], Extrapolation.CLAMP),
  }));

  const [first, second] = DEMO_PEOPLE;
  if (!first || !second) return null;

  return (
    <View style={styles.wrap}>
      <GestureDetector gesture={pan}>
        <Animated.View
          style={[{ width: cardW }, cardStyle, touchAction]}
          testID="swipe-demo-card"
          accessible
          accessibilityLabel="Tarjeta de ejemplo: Alba y Dani. Arrastra a la derecha para ¡Flechazo! o a la izquierda para No encajan, o usa los botones."
        >
          <Card padded={false} style={styles.card}>
            <View style={styles.people}>
              {[first, second].map((p) => (
                <View key={p.name} style={styles.person}>
                  <Portrait spec={p.spec} name={p.name} radius={radii.md} style={styles.portrait} />
                  <AppText variant="title">{p.name}</AppText>
                </View>
              ))}
              <View style={styles.connector} pointerEvents="none">
                <ConnectorMark size={64} />
              </View>
            </View>
            <View style={styles.tag}>
              <SimulatedTag label="Ejemplo" />
            </View>
            <Animated.View style={[styles.stamp, styles.stampLeft, fitStamp]} pointerEvents="none">
              <AppText variant="label">¡Flechazo!</AppText>
            </Animated.View>
            <Animated.View
              style={[styles.stamp, styles.stampRight, noFitStamp]}
              pointerEvents="none"
            >
              <AppText variant="label" tone="onPrimary">
                No encajan
              </AppText>
            </Animated.View>
          </Card>
        </Animated.View>
      </GestureDetector>
      <View style={styles.actions}>
        <View style={styles.slot}>
          <View style={highlight === 'no_fit' ? styles.hl : undefined}>
            <IconButton
              icon="close"
              tone="no_fit"
              size="lg"
              label="No encajan"
              onPress={() => fly('no_fit')}
              testID="demo-no-fit"
            />
          </View>
          <View aria-hidden>
            <AppText variant="label" tone="muted">
              No encajan
            </AppText>
          </View>
        </View>
        <View style={styles.slot}>
          <View style={highlight === 'fit' ? styles.hl : undefined}>
            <IconButton
              tone="fit"
              size="lg"
              label="¡Flechazo!"
              onPress={() => fly('fit')}
              testID="demo-fit"
            >
              <FlechazoMark size={MARK_SIZE} accentColor={colors.onPrimary} />
            </IconButton>
          </View>
          <View aria-hidden>
            <AppText variant="label" tone="accent">
              ¡Flechazo!
            </AppText>
          </View>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: 'center', gap: spacing.lg },
  card: { padding: spacing.md, gap: spacing.sm },
  people: { flexDirection: 'row', gap: spacing.md },
  person: { flex: 1, gap: spacing.xs },
  portrait: { width: '100%', aspectRatio: 3 / 4 },
  connector: { position: 'absolute', top: spacing.md, left: 0, right: 0, alignItems: 'center' },
  tag: { position: 'absolute', bottom: spacing.md, right: spacing.md },
  stamp: {
    position: 'absolute',
    top: spacing.lg,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radii.pill,
  },
  stampLeft: { left: spacing.lg, backgroundColor: verdictColors.fit.solid },
  stampRight: { right: spacing.lg, backgroundColor: verdictColors.no_fit.solid },
  actions: { flexDirection: 'row', gap: spacing.xxl },
  slot: { alignItems: 'center', gap: spacing.xs },
  hl: { borderRadius: radii.pill, borderWidth: 3, borderColor: colors.primaryLine, padding: 2 },
});
