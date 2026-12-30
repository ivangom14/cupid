import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Platform,
  StyleSheet,
  useWindowDimensions,
  View,
  type LayoutChangeEvent,
  type ViewStyle,
} from 'react-native';
import { GestureDetector, usePanGesture } from 'react-native-gesture-handler';
import Animated, {
  Extrapolation,
  interpolate,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withRepeat,
  withSequence,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';

import {
  AppText,
  Card,
  ConnectorMark,
  FlechazoMark,
  Icon,
  Portrait,
  SimulatedTag,
} from '@/components';
import { colors, motion, radii, spacing, verdictColors } from '@/design';
import { ActionBar } from '@/features/cupid/ActionBar';
import { haptic } from '@/lib/haptics';
import { useReducedMotion } from '@/lib/motion';

import { ILLUSTRATED_PEOPLE } from './illustratedPeople';

export type DemoDecision = 'fit' | 'no_fit';

interface Props {
  /** Se llama tras cada decisión de práctica (nunca se guarda ni se envía nada). */
  onDecision: (decision: DemoDecision) => void;
}

const touchAction = Platform.select({ web: { touchAction: 'pan-y' } as ViewStyle });
const CARD_MAX_WIDTH = 400;
/** Proporción alto/ancho máxima de los retratos de práctica (aprovechan pantallas altas, como Cupido). */
const PORTRAIT_MAX_RATIO = 1.9;
const MIN_PORTRAIT = spacing.huge * 3;
const NAME_ROW = spacing.xl + spacing.xs;
const STAMP_MARK = 18;
/** Desplazamiento del gesto de ejemplo que se repite hasta que la persona prueba. */
const NUDGE = spacing.lg;

/**
 * Tarjeta de práctica arrastrable. Gesto y botones reales (`ActionBar`) llaman a la misma función
 * de decisión, pero aquí no se registra nada. Mientras nadie la toca, la tarjeta se mece a ambos
 * lados para enseñar el deslizamiento (quieta con «reducir movimiento»).
 */
export function SwipeDemo({ onDecision }: Props) {
  const reduced = useReducedMotion();
  const { width } = useWindowDimensions();
  const cardW = Math.min(width - spacing.lg * 2, CARD_MAX_WIDTH);
  const threshold = cardW * motion.swipe.thresholdRatio;
  const x = useSharedValue(0);
  const hint = useSharedValue(0);
  const appear = useSharedValue(1);
  const busy = useRef(false);
  const [areaH, setAreaH] = useState(0);

  const stopHint = useCallback(() => {
    // Asignar una animación nueva sustituye a la que estaba en marcha.
    hint.set(withTiming(0, { duration: motion.fast }));
  }, [hint]);

  useEffect(() => {
    if (reduced) return;
    hint.set(
      withRepeat(
        withSequence(
          withDelay(900, withTiming(-NUDGE, { duration: 320 })),
          withTiming(NUDGE, { duration: 560 }),
          withTiming(0, { duration: 320 }),
          withDelay(1400, withTiming(0, { duration: 1 })),
        ),
        -1,
      ),
    );
  }, [hint, reduced]);

  const settle = useCallback(
    (decision: DemoDecision) => {
      haptic(decision === 'fit' ? 'success' : 'light');
      onDecision(decision);
      x.set(0);
      appear.set(0);
      appear.set(withTiming(1, { duration: reduced ? 0 : motion.base }));
      busy.current = false;
    },
    [onDecision, x, appear, reduced],
  );

  const fly = useCallback(
    (decision: DemoDecision) => {
      if (busy.current) return;
      busy.current = true;
      stopHint();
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
    [cardW, reduced, settle, stopHint, x],
  );

  const pan = usePanGesture({
    activeOffsetX: [-12, 12],
    onActivate: () => {
      'worklet';
      scheduleOnRN(stopHint);
    },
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

  const cardStyle = useAnimatedStyle(() => {
    const dx = x.get() + hint.get();
    return {
      opacity: appear.get(),
      transform: [
        { translateX: dx },
        {
          rotate: `${
            reduced
              ? 0
              : interpolate(
                  dx,
                  [-cardW, cardW],
                  [-motion.swipe.maxRotationDeg, motion.swipe.maxRotationDeg],
                )
          }deg`,
        },
      ],
    };
  });
  const fitStamp = useAnimatedStyle(() => ({
    opacity: interpolate(x.get(), [0, threshold], [0, 1], Extrapolation.CLAMP),
  }));
  const noFitStamp = useAnimatedStyle(() => ({
    opacity: interpolate(x.get(), [-threshold, 0], [1, 0], Extrapolation.CLAMP),
  }));

  const [first, second] = ILLUSTRATED_PEOPLE;
  if (!first || !second) return null;

  const onAreaLayout = (e: LayoutChangeEvent) => {
    const h = Math.round(e.nativeEvent.layout.height);
    if (h > 0 && h !== areaH) setAreaH(h);
  };
  // Los retratos ocupan el alto que sobra (nombre y márgenes aparte), hasta PORTRAIT_MAX_RATIO.
  const colW = (cardW - spacing.sm * 2 - spacing.sm) / 2;
  const portraitH =
    areaH > 0
      ? Math.round(
          Math.min(
            colW * PORTRAIT_MAX_RATIO,
            Math.max(MIN_PORTRAIT, areaH - NAME_ROW - spacing.sm * 3),
          ),
        )
      : Math.round(colW * 1.2);

  return (
    <View style={styles.wrap}>
      <View style={styles.area} onLayout={onAreaLayout}>
        <GestureDetector gesture={pan}>
          <Animated.View
            style={[{ width: cardW }, cardStyle, touchAction]}
            testID="swipe-demo-card"
            accessible
            accessibilityLabel="Tarjeta de ejemplo: Alba y Dani. Desliza a la derecha para ¡Flechazo! o a la izquierda para No encajan, o usa los botones."
          >
            <Card padded={false} style={styles.card}>
              <View style={styles.people}>
                {[first, second].map((p) => (
                  <View key={p.name} style={styles.person}>
                    <Portrait
                      spec={p.spec}
                      name={p.name}
                      radius={radii.md}
                      style={{ width: '100%', height: portraitH }}
                    />
                    <AppText variant="bodyStrong">{p.name}</AppText>
                  </View>
                ))}
                <View style={[styles.connector, { top: portraitH / 2 }]} pointerEvents="none">
                  <View style={styles.connectorBubble}>
                    <ConnectorMark size={spacing.xxxl} />
                  </View>
                </View>
              </View>
              <View style={styles.tag}>
                <SimulatedTag label="Ejemplo" />
              </View>
              <Animated.View
                style={[styles.stamp, styles.stampLeft, fitStamp]}
                pointerEvents="none"
                aria-hidden
              >
                <FlechazoMark size={STAMP_MARK} tone="onAccent" sparkle={false} />
                <AppText variant="label" tone="onPrimary">
                  ¡Flechazo!
                </AppText>
              </Animated.View>
              <Animated.View
                style={[styles.stamp, styles.stampRight, noFitStamp]}
                pointerEvents="none"
                aria-hidden
              >
                <AppText variant="label" tone="onStrong">
                  No encajan
                </AppText>
              </Animated.View>
            </Card>
          </Animated.View>
        </GestureDetector>
      </View>
      <View style={styles.swipeHint} aria-hidden>
        <Icon name="arrow-back" size={spacing.lg} color={colors.inkSubtle} />
        <AppText variant="caption" tone="subtle">
          Desliza
        </AppText>
        <Icon name="arrow-forward" size={spacing.lg} color={colors.inkSubtle} />
      </View>
      <ActionBar onDecide={fly} />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, minHeight: spacing.huge * 8, gap: spacing.sm },
  area: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  card: { padding: spacing.sm, gap: spacing.sm },
  people: { flexDirection: 'row', gap: spacing.sm },
  person: { flex: 1, gap: spacing.xs },
  connector: { position: 'absolute', left: 0, right: 0, alignItems: 'center' },
  connectorBubble: {
    backgroundColor: colors.surface,
    borderRadius: radii.pill,
    paddingHorizontal: spacing.xs,
    paddingVertical: spacing.xxs,
  },
  tag: { position: 'absolute', bottom: spacing.sm, right: spacing.sm },
  stamp: {
    position: 'absolute',
    top: spacing.md,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radii.pill,
  },
  stampLeft: { left: spacing.md, backgroundColor: verdictColors.fit.solid },
  stampRight: { right: spacing.md, backgroundColor: verdictColors.no_fit.solid },
  swipeHint: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.sm,
  },
});
