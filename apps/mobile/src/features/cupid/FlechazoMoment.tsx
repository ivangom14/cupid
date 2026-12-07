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
import Svg, { Path } from 'react-native-svg';

import { AppText, FlechazoMark } from '@/components';
import { colors, motion, radii, shadows, spacing } from '@/design';
import { useReducedMotion } from '@/lib/motion';

const { arrow: ARROW_MS, burst: BURST_MS } = motion.flechazo;
/** Duración total del momento (ms): vuelo de la flecha + destello. Es solo decoración. */
export const FLECHAZO_DURATION = ARROW_MS + BURST_MS;
/** Con «reducir movimiento»: fundido de entrada, pausa y fundido de salida. */
const REDUCED_IN_MS = motion.fast;
const REDUCED_HOLD_MS = motion.slow;

const ARROW_LEN = spacing.xxxl;
const ARROW_THICK = spacing.xl;
const ARC_HEIGHT = spacing.huge + spacing.xl;
const BURST_RADIUS = spacing.huge + spacing.xl;
const PARTICLE = spacing.sm;
const MARK_SIZE = spacing.huge + spacing.xxl;
/** Los dos extremos del vuelo, como fracción del ancho: el centro de cada foto. */
const FROM = 0.25;
const TO = 0.75;
const BURST_COLORS = [colors.accent, colors.lime, colors.primary] as const;
const PARTICLES = 9;

interface Props {
  /** Cambia en cada ¡Flechazo! para relanzar el momento. 0 = nada que mostrar. */
  trigger: number;
}

/** Flecha horizontal (apunta a +x); se rota según la tangente del arco. */
function ArrowGlyph() {
  return (
    <Svg width={ARROW_LEN} height={ARROW_THICK} viewBox="0 0 32 20" aria-hidden>
      <Path
        d="M2 10 H29 M22 3 L29 10 L22 17 M2 10 L2 4 M2 10 L2 16 M7 10 L7 5 M7 10 L7 15"
        stroke={colors.accent}
        strokeWidth={3}
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
    </Svg>
  );
}

function Particle({
  index,
  progress,
  start,
}: {
  index: number;
  progress: SharedValue<number>;
  start: number;
}) {
  const angle = (index / PARTICLES) * Math.PI * 2;
  const color = BURST_COLORS[index % BURST_COLORS.length] ?? colors.accent;
  const style = useAnimatedStyle(() => {
    const t = interpolate(progress.get(), [start, 1], [0, 1], Extrapolation.CLAMP);
    const r = BURST_RADIUS * (0.55 + 0.45 * (index % 2)) * t;
    return {
      opacity: interpolate(t, [0, 0.15, 1], [0, 1, 0]),
      transform: [
        { translateX: Math.cos(angle) * r },
        { translateY: Math.sin(angle) * r },
        { scale: 1 - 0.6 * t },
      ],
    };
  });
  return <Animated.View style={[styles.particle, { backgroundColor: color }, style]} />;
}

/**
 * Momento «¡Flechazo!»: una flecha recorre un arco entre las dos fotos y estalla en un destello.
 * Es la recomendación de un Cupido, nunca un match. No captura toques (la siguiente pareja ya está
 * debajo y es utilizable de inmediato) y los lectores de pantalla ya reciben el aviso del registro.
 */
export function FlechazoMoment({ trigger }: Props) {
  const reduced = useReducedMotion();
  const [hiddenFor, setHiddenFor] = useState(0);
  const [stageW, setStageW] = useState(0);
  const progress = useSharedValue(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (trigger === 0) return;
    const total = reduced ? REDUCED_IN_MS * 2 + REDUCED_HOLD_MS : FLECHAZO_DURATION;
    progress.set(0);
    progress.set(withTiming(1, { duration: total, easing: Easing.linear }));
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setHiddenFor(trigger), total);
  }, [trigger, progress, reduced]);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  const landing = ARROW_MS / FLECHAZO_DURATION;
  const x0 = stageW * FROM;
  const x1 = stageW * TO;

  const arrowStyle = useAnimatedStyle(() => {
    const t = Math.min(1, progress.get() / landing);
    const eased = 1 - (1 - t) * (1 - t);
    const x = x0 + (x1 - x0) * eased;
    // Arco parabólico; la tangente da la inclinación de la flecha.
    const y = ARC_HEIGHT - 4 * ARC_HEIGHT * eased * (1 - eased);
    const dy = -4 * ARC_HEIGHT * (1 - 2 * eased);
    const angle = Math.atan2(dy, x1 - x0);
    return {
      opacity: interpolate(progress.get(), [0, 0.05, landing, landing + 0.05], [0, 1, 1, 0]),
      transform: [
        { translateX: x - ARROW_LEN / 2 },
        { translateY: y - ARROW_THICK / 2 },
        { rotate: `${angle}rad` },
      ],
    };
  });

  const burstStyle = useAnimatedStyle(() => ({
    opacity: reduced
      ? interpolate(progress.get(), [0, 0.2, 0.8, 1], [0, 1, 1, 0])
      : interpolate(progress.get(), [landing - 0.02, landing + 0.06, 0.95, 1], [0, 1, 1, 0]),
    transform: [
      {
        scale: reduced
          ? 1
          : interpolate(progress.get(), [landing, landing + 0.12], [0.5, 1], Extrapolation.CLAMP),
      },
    ],
  }));

  if (trigger === 0 || hiddenFor === trigger) return null;
  const onLayout = (e: LayoutChangeEvent) => setStageW(e.nativeEvent.layout.width);
  return (
    <View
      style={[StyleSheet.absoluteFill, styles.overlay]}
      pointerEvents="none"
      importantForAccessibility="no-hide-descendants"
      accessibilityElementsHidden
      testID="flechazo-moment"
      onLayout={onLayout}
    >
      <View style={styles.stage}>
        {reduced ? null : (
          <>
            <View style={[styles.arc, { height: ARC_HEIGHT + ARROW_THICK }]}>
              <Animated.View style={[styles.arrow, arrowStyle]}>
                <ArrowGlyph />
              </Animated.View>
            </View>
            <View style={styles.burstOrigin}>
              {Array.from({ length: PARTICLES }, (_, i) => (
                <Particle key={i} index={i} progress={progress} start={landing} />
              ))}
            </View>
          </>
        )}
        <Animated.View style={[styles.badge, burstStyle]}>
          <FlechazoMark size={MARK_SIZE} />
          <AppText variant="h2" tone="accent">
            ¡Flechazo!
          </AppText>
          <AppText variant="caption" tone="muted" style={styles.center}>
            Tu recomendación ha llegado a los dos. No es un match.
          </AppText>
        </Animated.View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  overlay: { alignItems: 'center' },
  stage: { position: 'absolute', top: '12%', left: 0, right: 0, alignItems: 'center' },
  arc: { alignSelf: 'stretch' },
  arrow: { position: 'absolute', left: 0, top: 0 },
  burstOrigin: {
    position: 'absolute',
    top: ARC_HEIGHT + ARROW_THICK / 2,
    left: `${TO * 100}%`,
    width: 0,
    height: 0,
    alignItems: 'center',
    justifyContent: 'center',
  },
  particle: {
    position: 'absolute',
    width: PARTICLE,
    height: PARTICLE,
    borderRadius: radii.pill,
  },
  badge: {
    alignItems: 'center',
    gap: spacing.xs,
    maxWidth: '80%',
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.md,
    borderRadius: radii.lg,
    backgroundColor: colors.surface,
    ...shadows.floating,
  },
  center: { textAlign: 'center' },
});
