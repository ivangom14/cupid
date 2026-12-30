import { useEffect } from 'react';
import { StyleSheet, View } from 'react-native';
import Animated, {
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withSequence,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Circle, G } from 'react-native-svg';

import { AppText } from '@/components';
import { colors, levelColors, motion, radii, ring, strokes } from '@/design';
import type { LevelId, RingSegment } from '@/domain/reputation';
import { useReducedMotion } from '@/lib/motion';

const SIZE = { md: 88, ml: 112, lg: 148 } as const;
const R = 50 - ring.stroke / 2 - 1;
const C = 2 * Math.PI * R;

interface Props {
  level: LevelId;
  /** Requisitos del siguiente nivel (un segmento por requisito). */
  segments: readonly RingSegment[];
  size?: keyof typeof SIZE;
  /** Fondo claro: la pista del anillo usa el tono lavanda en lugar del de noche. */
  onLight?: boolean;
  /** Apagado (cuenta en pausa): sin color de nivel. */
  muted?: boolean;
  /** Índices de segmentos recién cumplidos: se encienden con una animación breve. */
  fresh?: readonly number[];
  /** Subida de nivel: el medallón hace un pequeño «pop» una vez. */
  pop?: boolean;
  /** Etiqueta y valor accesibles del anillo (barra de progreso, sin cifras visibles). */
  label: string;
  valueText: string;
  value: number;
  testID?: string;
}

/** Capa animada a pantalla completa del medallón (un segmento o la moneda central). */
function Layer({
  children,
  animate,
  delay,
  kind,
}: {
  children: React.ReactNode;
  animate: boolean;
  delay: number;
  kind: 'segment' | 'core';
}) {
  const reduced = useReducedMotion();
  const run = animate && !reduced;
  const v = useSharedValue(run ? 0 : 1);
  useEffect(() => {
    if (!run) return;
    v.value = 0;
    v.value =
      kind === 'segment'
        ? withDelay(delay, withTiming(1, { duration: motion.slow }))
        : withDelay(
            delay,
            withSequence(
              withTiming(1.08, { duration: motion.base }),
              withTiming(1, { duration: motion.base }),
            ),
          );
  }, [run, delay, kind, v]);
  const style = useAnimatedStyle(() =>
    kind === 'segment'
      ? { opacity: v.value, transform: [{ scale: 0.86 + 0.14 * v.value }] }
      : { transform: [{ scale: v.value === 0 ? 0.92 : v.value }] },
  );
  return (
    <Animated.View pointerEvents="none" style={[StyleSheet.absoluteFill, style]}>
      {children}
    </Animated.View>
  );
}

function arc(k: number, n: number, length: number, color: string) {
  const gap = n > 1 ? ring.gap : 0;
  return (
    <Circle
      cx={50}
      cy={50}
      r={R}
      fill="none"
      stroke={color}
      strokeWidth={ring.stroke}
      strokeLinecap={n > 1 ? 'round' : 'butt'}
      strokeDasharray={`${Math.max(0.01, length)} ${C}`}
      // El trazo empieza a las 3; un cuarto de vuelta lo lleva a las 12 (sin `rotation`, que en web
      // genera una propiedad DOM inválida).
      strokeDashoffset={C / 4 - (k * (C / n) + gap / 2)}
    />
  );
}

/**
 * Medallón de nivel (R3): moneda con la cifra del nivel en su color y un anillo con un segmento por
 * requisito del siguiente nivel. Cumplido = color del nivel; parcial = parte del segmento; pendiente
 * = pista. Nunca muestra porcentajes ni la puntuación interna.
 */
export function LevelMedallion({
  level,
  segments,
  size = 'md',
  onLight,
  muted,
  fresh = [],
  pop,
  label,
  valueText,
  value,
  testID,
}: Props) {
  const px = SIZE[size];
  const n = Math.max(1, segments.length);
  const seg = C / n - (n > 1 ? ring.gap : 0);
  const palette = muted
    ? { bg: colors.surfaceRaised, fg: colors.inkSubtle, ring: colors.inkSubtle }
    : levelColors[level];
  const track = onLight || muted ? ring.trackLight : ring.track;
  const inset = Math.round(px * 0.15);
  return (
    <View
      style={{ width: px, height: px }}
      accessible
      accessibilityRole="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={value}
      aria-valuetext={valueText}
      testID={testID}
    >
      <Svg width={px} height={px} viewBox="0 0 100 100" style={StyleSheet.absoluteFill}>
        {Array.from({ length: n }, (_, k) => (
          <G key={k}>{arc(k, n, seg, track)}</G>
        ))}
      </Svg>
      {segments.map((s, k) =>
        s.fraction > 0 ? (
          <Layer key={s.id} animate={fresh.includes(k)} delay={k * motion.fast} kind="segment">
            <Svg width={px} height={px} viewBox="0 0 100 100">
              {arc(k, n, seg * s.fraction, palette.ring)}
            </Svg>
          </Layer>
        ) : null,
      )}
      <Layer animate={Boolean(pop)} delay={motion.fast} kind="core">
        <View
          style={[
            styles.core,
            {
              top: inset,
              left: inset,
              right: inset,
              bottom: inset,
              backgroundColor: palette.bg,
              borderColor: muted ? colors.inkSubtle : level === 6 ? palette.fg : colors.stroke,
            },
          ]}
        >
          <AppText variant={size === 'md' ? 'h1' : 'display'} style={{ color: palette.fg }}>
            {level}
          </AppText>
        </View>
      </Layer>
    </View>
  );
}

const styles = StyleSheet.create({
  core: {
    position: 'absolute',
    borderRadius: radii.pill,
    borderWidth: strokes.bold,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
