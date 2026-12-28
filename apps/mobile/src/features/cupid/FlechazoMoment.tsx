import { useEffect, useRef, useState } from 'react';
import { StyleSheet, View, type LayoutChangeEvent } from 'react-native';
import Animated, {
  Easing,
  Extrapolation,
  interpolate,
  useAnimatedStyle,
  useSharedValue,
  withTiming,
  type SharedValue,
} from 'react-native-reanimated';
import Svg, { G, Path } from 'react-native-svg';

import { FLECHAZO_PATHS } from '@/components';
import { colors, motion, radii, spacing } from '@/design';
import type { CandidatePair } from '@/domain';
import { useReducedMotion } from '@/lib/motion';

import type { QuipView } from './hooks';
import { PairCard } from './PairCard';

/**
 * Línea de tiempo del momento «¡Flechazo!» (ms desde el voto). Es solo decoración: el voto ya está
 * registrado y la pareja siguiente es utilizable desde el primer instante.
 *   1. el corazón se expande            0 – 170
 *   2. la flecha cruza y une las fotos  120 – 380
 *   3. destello                          340 – 520
 *   4. la tarjeta sale                   460 – 700
 */
export const FLECHAZO_TOTAL_MS = 700;
/** Con «reducir movimiento»: solo un fundido breve del símbolo, sin desplazamientos. */
export const FLECHAZO_REDUCED_MS = motion.fast + motion.base;

const at = (ms: number) => ms / FLECHAZO_TOTAL_MS;
const T = {
  heartEnd: at(170),
  arrowStart: at(120),
  arrowEnd: at(380),
  sparkStart: at(340),
  sparkEnd: at(520),
  exitStart: at(460),
} as const;

const SETTLE = 0.17;
const BACKDROP_OPACITY = 0.7;

export interface MomentRequest {
  /** Identificador único de cada ¡Flechazo! (relanza la animación). */
  id: number;
  /** La pareja que se va (instantánea): la siguiente ya está debajo. */
  pair: CandidatePair;
  /** La frase que se veía en la tarjeta (cuentas). */
  quip?: QuipView;
  /** Desplazamiento horizontal con el que venía la tarjeta (px): evita saltos tras un swipe. */
  fromX: number;
}

interface Props {
  moment: MomentRequest | null;
  cardWidth: number;
  cardHeight?: number;
  onDone: (id: number) => void;
}

function FlechazoSymbol({
  progress,
  stageW,
  reduced,
}: {
  progress: SharedValue<number>;
  stageW: number;
  reduced: boolean;
}) {
  const dist = stageW / 2;
  const heartSize = dist * 0.62;
  const arrowSize = dist * 1.12;
  const sparkSize = dist * 0.34;

  const backdrop = useAnimatedStyle(() => ({
    opacity: reduced
      ? interpolate(progress.get(), [0, 0.3, 0.7, 1], [0, 1, 1, 0]) * BACKDROP_OPACITY
      : interpolate(progress.get(), [0, T.heartEnd, T.exitStart, 1], [0, 1, 1, 0]) *
        BACKDROP_OPACITY,
  }));
  const heart = useAnimatedStyle(() => {
    const p = progress.get();
    if (reduced) {
      return { opacity: interpolate(p, [0, 0.3, 0.7, 1], [0, 1, 1, 0]) };
    }
    return {
      opacity: interpolate(p, [0, 0.04, 1], [0, 1, 1]),
      transform: [
        {
          scale: interpolate(
            p,
            [0, T.heartEnd * 0.7, T.heartEnd * 1.3, T.arrowEnd],
            [0.3, 1.25, 1, 1],
            Extrapolation.CLAMP,
          ),
        },
      ],
    };
  });
  const arrow = useAnimatedStyle(() => {
    const t = interpolate(progress.get(), [T.arrowStart, T.arrowEnd], [0, 1], Extrapolation.CLAMP);
    const eased = 1 - (1 - t) * (1 - t) * (1 - t);
    return {
      opacity: interpolate(t, [0, 0.15, 1], [0, 1, 1]),
      transform: [{ translateX: -arrowSize * 0.9 * (1 - eased) }, { rotate: '45deg' }],
    };
  });
  const spark = useAnimatedStyle(() => {
    const t = interpolate(progress.get(), [T.sparkStart, T.sparkEnd], [0, 1], Extrapolation.CLAMP);
    return {
      opacity: interpolate(t, [0, 0.25, 1], [0, 1, 0]),
      transform: [{ scale: interpolate(t, [0, 0.4, 1], [0.2, 1.3, 0.9]) }],
    };
  });

  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="none">
      <Animated.View style={[StyleSheet.absoluteFill, styles.backdrop, backdrop]} />
      <View style={[StyleSheet.absoluteFill, styles.center]}>
        <Animated.View style={[styles.layer, heart]}>
          <Svg width={heartSize} height={heartSize} viewBox="0 0 48 48" aria-hidden>
            <Path d={FLECHAZO_PATHS.heart} fill={colors.accent} />
          </Svg>
        </Animated.View>
        {reduced ? null : (
          <>
            <Animated.View style={[styles.layer, arrow]} testID="flechazo-arrow">
              <Svg width={arrowSize} height={arrowSize} viewBox="0 0 48 48" aria-hidden>
                <Path
                  d={FLECHAZO_PATHS.shaft}
                  stroke={colors.onNight}
                  strokeWidth={3.2}
                  strokeLinecap="round"
                  fill="none"
                />
                <G fill={colors.onNight}>
                  {FLECHAZO_PATHS.feathers.map((d) => (
                    <Path key={d} d={d} />
                  ))}
                </G>
                <Path
                  d={FLECHAZO_PATHS.head}
                  fill={colors.onNight}
                  stroke={colors.onNight}
                  strokeWidth={2.2}
                  strokeLinejoin="round"
                />
              </Svg>
            </Animated.View>
            <Animated.View
              style={[styles.layer, { marginLeft: dist * 0.34, marginTop: -dist * 0.3 }, spark]}
              testID="flechazo-spark"
            >
              <Svg width={sparkSize} height={sparkSize} viewBox="4 4 13 13" aria-hidden>
                <Path d={FLECHAZO_PATHS.spark} fill={colors.lime} />
              </Svg>
            </Animated.View>
          </>
        )}
      </View>
    </View>
  );
}

/**
 * Momento «¡Flechazo!»: sobre la pareja que se va, el corazón se expande, una flecha cruza y une
 * las dos fotos, hay un destello y la tarjeta sale. Dura ~0,7 s, no captura toques y la pareja
 * siguiente (ya montada debajo) responde desde el primer instante. Nunca es un match ni una
 * pantalla de celebración. Con «reducir movimiento» solo hay un fundido breve del símbolo.
 */
export function FlechazoMoment({ moment, cardWidth, cardHeight, onDone }: Props) {
  const reduced = useReducedMotion();
  const progress = useSharedValue(0);
  const [stageW, setStageW] = useState(cardWidth);
  const onDoneRef = useRef(onDone);
  useEffect(() => {
    onDoneRef.current = onDone;
  }, [onDone]);

  const id = moment?.id;
  useEffect(() => {
    if (id === undefined) return;
    const total = reduced ? FLECHAZO_REDUCED_MS : FLECHAZO_TOTAL_MS;
    progress.set(0);
    progress.set(withTiming(1, { duration: total, easing: Easing.linear }));
    const timer = setTimeout(() => onDoneRef.current(id), total + spacing.xxxl);
    return () => clearTimeout(timer);
  }, [id, reduced, progress]);

  const fromX = moment?.fromX ?? 0;
  const style = useAnimatedStyle(() => {
    const p = progress.get();
    if (reduced) {
      return { opacity: interpolate(p, [0, 0.7, 1], [1, 1, 0], Extrapolation.CLAMP) };
    }
    const settle = interpolate(p, [0, SETTLE], [1, 0], Extrapolation.CLAMP);
    const e = interpolate(p, [T.exitStart, 1], [0, 1], Extrapolation.CLAMP);
    const out = e * e;
    return {
      opacity: interpolate(e, [0, 0.7, 1], [1, 1, 0]),
      transform: [
        { translateX: fromX * settle + out * cardWidth * 1.3 },
        { rotate: `${out * motion.swipe.maxRotationDeg}deg` },
      ],
    };
  });

  if (!moment) return null;
  const onLayout = (e: LayoutChangeEvent) => setStageW(e.nativeEvent.layout.width);
  return (
    <Animated.View
      style={[styles.snapshot, { width: cardWidth }, style]}
      pointerEvents="none"
      aria-hidden
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      testID="flechazo-moment"
    >
      <PairCard
        pair={moment.pair}
        quip={moment.quip}
        width={cardWidth}
        availableHeight={cardHeight}
        overlay={
          <View style={StyleSheet.absoluteFill} onLayout={onLayout} pointerEvents="none">
            <FlechazoSymbol progress={progress} stageW={stageW} reduced={reduced} />
          </View>
        }
      />
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  snapshot: { position: 'absolute', top: 0, left: 0 },
  backdrop: { backgroundColor: colors.night, borderRadius: radii.md },
  center: { alignItems: 'center', justifyContent: 'center' },
  layer: { position: 'absolute' },
});
