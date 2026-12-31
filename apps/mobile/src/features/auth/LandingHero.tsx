import { useEffect } from 'react';
import { StyleSheet, View } from 'react-native';
import Animated, {
  Easing,
  Extrapolation,
  interpolate,
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withTiming,
  type SharedValue,
} from 'react-native-reanimated';

import { AppText, FlechazoMark, Icon, Portrait } from '@/components';
import { colors, radii, shadows, spacing, strokes } from '@/design';
import { ILLUSTRATED_PEOPLE } from '@/features/onboarding/illustratedPeople';
import { useReducedMotion } from '@/lib/motion';

/**
 * Portada animada del acceso: una escena breve en bucle, como un *reel*, con personajes ILUSTRADOS
 * (nunca fotos ni perfiles). Cada pareja recorre tres tiempos — tus amistades la proponen, la
 * comunidad dice «¡Flechazo!» y tú decides — para que quede claro que un Flechazo no es un match.
 * Todo corre en el hilo de UI (una sola variable compartida); con «reducir movimiento» se muestra
 * un fotograma fijo.
 */

/** Duración de un tiempo (beat). Una pareja = 3 tiempos; el bucle alterna dos parejas. */
const BEAT_MS = 2800;
const BEATS_PER_PAIR = 3;
const PAIRS = 2;
const LOOP = BEATS_PER_PAIR * PAIRS;

const CAPTIONS = ['Tus amistades proponen', 'La comunidad: ¡Flechazo!', 'Y tú decides'] as const;
const STATIC_CAPTION = 'Tus amistades proponen, la comunidad vota y tú decides';
const A11Y_LABEL =
  'Animación: tus amistades proponen una pareja, la comunidad dice ¡Flechazo! y tú decides.';

/** Alturas mínima y máxima de la escena; por debajo de la mínima no se muestra. */
export const HERO_MIN_HEIGHT = 176;
export const HERO_MAX_HEIGHT = 300;

interface Sizes {
  stage: number;
  card: number;
  cardsTop: number;
  flechazo: number;
  helloBottom: number;
}

/**
 * Tamaños proporcionales a la altura disponible (de 176 a 300 px, interpolados). Por debajo de 176
 * los nombres de las tarjetas se cortan y el Flechazo los tapa: la escena no se muestra.
 */
function sizesFor(height: number): Sizes {
  const stage = Math.round(Math.min(HERO_MAX_HEIGHT, Math.max(HERO_MIN_HEIGHT, height)));
  const k = (stage - HERO_MIN_HEIGHT) / (HERO_MAX_HEIGHT - HERO_MIN_HEIGHT);
  const lerp = (a: number, b: number) => Math.round(a + (b - a) * k);
  return {
    stage,
    card: lerp(72, 128),
    cardsTop: lerp(spacing.sm, spacing.xl),
    flechazo: lerp(40, 52),
    helloBottom: lerp(spacing.xxxl + spacing.xxs, spacing.huge + spacing.xxs),
  };
}

/** Tiempo local (0–3) de la pareja `index`; fuera de su ventana, -1. */
function localTime(t: number, index: number): number {
  'worklet';
  const local = t - index * BEATS_PER_PAIR;
  return local >= 0 && local < BEATS_PER_PAIR ? local : -1;
}

function Polaroid({
  person,
  width,
  side,
  t,
  index,
  stageWidth,
}: {
  person: (typeof ILLUSTRATED_PEOPLE)[number];
  width: number;
  side: -1 | 1;
  t: SharedValue<number>;
  index: number;
  stageWidth: number;
}) {
  const rest = width * 0.62; // separación del centro en los dos primeros tiempos
  const close = width * 0.53; // al decidir, se juntan
  const style = useAnimatedStyle(() => {
    const l = localTime(t.value, index);
    if (l < 0) return { opacity: 0 };
    const enter = interpolate(l, [0, 0.35], [stageWidth * 0.7, 0], Extrapolation.CLAMP);
    const gap = interpolate(l, [2, 2.3], [rest, close], Extrapolation.CLAMP);
    const tilt = interpolate(l, [0, 0.35, 2, 2.3], [side * 18, side * 7, side * 7, side * 3], {
      extrapolateLeft: Extrapolation.CLAMP,
      extrapolateRight: Extrapolation.CLAMP,
    });
    const bob = Math.sin(l * Math.PI * 1.4 + (side > 0 ? 1 : 0)) * 3;
    const opacity = interpolate(l, [0, 0.12, 2.82, 3], [0, 1, 1, 0], Extrapolation.CLAMP);
    return {
      opacity,
      transform: [
        { translateX: side * (gap + enter) },
        { translateY: bob },
        { rotate: `${tilt}deg` },
      ],
    };
  });
  const photo = width - spacing.sm * 2;
  return (
    <Animated.View style={[styles.polaroid, { width, marginLeft: -width / 2 }, style]}>
      <Portrait
        spec={person.spec}
        name={person.name}
        radius={radii.xs}
        style={{ width: photo, height: photo * 1.25 }}
      />
      <AppText variant="label" style={styles.polaroidName} numberOfLines={1}>
        {person.name}
      </AppText>
    </Animated.View>
  );
}

function Flechazo({ t, index, size }: { t: SharedValue<number>; index: number; size: number }) {
  const style = useAnimatedStyle(() => {
    const l = localTime(t.value, index);
    if (l < 0) return { opacity: 0 };
    const scale = interpolate(l, [1, 1.18, 1.32, 2, 2.3], [0, 1.25, 1, 1, 0.72], {
      extrapolateLeft: Extrapolation.CLAMP,
      extrapolateRight: Extrapolation.CLAMP,
    });
    const lift = interpolate(l, [2, 2.3], [0, -size * 0.9], Extrapolation.CLAMP);
    const opacity = interpolate(l, [1, 1.08, 2.82, 3], [0, 1, 1, 0], Extrapolation.CLAMP);
    return { opacity, transform: [{ translateY: lift }, { scale }] };
  });
  return (
    <Animated.View style={[styles.center, { marginLeft: -size / 2, top: '38%' }, style]}>
      <View style={[styles.flechazoBadge, { width: size, height: size, borderRadius: size / 2 }]}>
        <FlechazoMark size={size * 0.66} tone="onLight" testID="landing-flechazo" />
      </View>
    </Animated.View>
  );
}

function Hello({ t, index, bottom }: { t: SharedValue<number>; index: number; bottom: number }) {
  const style = useAnimatedStyle(() => {
    const l = localTime(t.value, index);
    if (l < 0) return { opacity: 0 };
    const scale = interpolate(l, [2.3, 2.45, 2.55], [0, 1.15, 1], Extrapolation.CLAMP);
    const opacity = interpolate(l, [2.3, 2.38, 2.82, 3], [0, 1, 1, 0], Extrapolation.CLAMP);
    return { opacity, transform: [{ scale }] };
  });
  return (
    <Animated.View style={[styles.hello, { bottom }, style]}>
      <Icon name="chatbubble-ellipses" size={16} color={colors.onLime} />
      <AppText variant="label" style={styles.helloText}>
        ¡Hola!
      </AppText>
    </Animated.View>
  );
}

function Blob({
  t,
  color,
  size,
  x,
  y,
  phase,
}: {
  t: SharedValue<number>;
  color: string;
  size: number;
  x: number;
  y: number;
  phase: number;
}) {
  const style = useAnimatedStyle(() => {
    const a = (t.value / LOOP) * Math.PI * 2 + phase;
    return {
      transform: [
        { translateX: Math.cos(a) * size * 0.12 },
        { translateY: Math.sin(a) * size * 0.1 },
        { scale: 1 + Math.sin(a * 2) * 0.06 },
      ],
    };
  });
  return (
    <Animated.View
      style={[
        styles.blob,
        { backgroundColor: color, width: size, height: size, borderRadius: size / 2 },
        { left: `${x}%`, top: `${y}%`, marginLeft: -size / 2, marginTop: -size / 2 },
        style,
      ]}
    />
  );
}

function Caption({ t, beat, text }: { t: SharedValue<number>; beat: number; text: string }) {
  const style = useAnimatedStyle(() => {
    const local = t.value % BEATS_PER_PAIR;
    const opacity = interpolate(
      local,
      [beat, beat + 0.1, beat + 0.88, beat + 1],
      [0, 1, 1, 0],
      Extrapolation.CLAMP,
    );
    const y = interpolate(local, [beat, beat + 0.14], [8, 0], Extrapolation.CLAMP);
    return { opacity, transform: [{ translateY: y }] };
  });
  return (
    <Animated.View style={[styles.captionItem, style]}>
      <AppText variant="label" style={styles.captionText} numberOfLines={1}>
        {text}
      </AppText>
    </Animated.View>
  );
}

export function LandingHero({ height, width }: { height: number; width: number }) {
  const reduced = useReducedMotion();
  const t = useSharedValue(reduced ? 2.6 : 0);
  const { stage, card, cardsTop, flechazo, helloBottom } = sizesFor(height);

  useEffect(() => {
    if (reduced) {
      t.value = 2.6; // fotograma fijo: la primera pareja ya junta, con el Flechazo y el «¡Hola!»
      return;
    }
    t.value = 0;
    t.value = withRepeat(
      withTiming(LOOP, { duration: BEAT_MS * LOOP, easing: Easing.linear }),
      -1,
      false,
    );
  }, [reduced, t]);

  const pairs = [0, 1].map((i) => [ILLUSTRATED_PEOPLE[i * 2], ILLUSTRATED_PEOPLE[i * 2 + 1]]);

  return (
    <View
      style={[styles.stage, { height: stage }]}
      accessible
      accessibilityRole="image"
      accessibilityLabel={A11Y_LABEL}
      testID="landing-hero"
    >
      <Blob t={t} color={colors.primary} size={stage * 0.7} x={12} y={18} phase={0} />
      <Blob t={t} color={colors.lilac} size={stage * 0.55} x={94} y={36} phase={2} />
      <Blob t={t} color={colors.lime} size={stage * 0.28} x={80} y={2} phase={4} />
      <View style={styles.scene} importantForAccessibility="no-hide-descendants">
        {pairs.map(([a, b], i) =>
          a && b ? (
            <View key={a.name} style={StyleSheet.absoluteFill} pointerEvents="none">
              <View style={[styles.cards, { top: cardsTop }]}>
                <Polaroid person={a} width={card} side={-1} t={t} index={i} stageWidth={width} />
                <Polaroid person={b} width={card} side={1} t={t} index={i} stageWidth={width} />
              </View>
              <Flechazo t={t} index={i} size={flechazo} />
              <Hello t={t} index={i} bottom={helloBottom} />
            </View>
          ) : null,
        )}
      </View>
      <View style={styles.caption} importantForAccessibility="no-hide-descendants">
        {reduced ? (
          <AppText variant="label" style={styles.captionText} numberOfLines={2}>
            {STATIC_CAPTION}
          </AppText>
        ) : (
          CAPTIONS.map((text, beat) => <Caption key={text} t={t} beat={beat} text={text} />)
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  stage: {
    backgroundColor: colors.night,
    borderRadius: radii.xl,
    overflow: 'hidden',
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    ...shadows.sticker,
  },
  blob: { position: 'absolute', opacity: 0.85 },
  scene: { position: 'absolute', top: 0, right: 0, bottom: 0, left: 0 },
  cards: { position: 'absolute', left: '50%', right: 0, bottom: 0 },
  polaroid: {
    position: 'absolute',
    left: 0,
    backgroundColor: colors.surface,
    padding: spacing.sm,
    paddingBottom: spacing.xs,
    borderRadius: radii.sm,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    alignItems: 'center',
    gap: spacing.xxs,
    ...shadows.sticker,
  },
  polaroidName: { color: colors.ink },
  center: { position: 'absolute', left: '50%' },
  flechazoBadge: {
    backgroundColor: colors.surface,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    alignItems: 'center',
    justifyContent: 'center',
    ...shadows.sticker,
  },
  hello: {
    position: 'absolute',
    alignSelf: 'center',
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    backgroundColor: colors.lime,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    borderRadius: radii.pill,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
  },
  helloText: { color: colors.onLime },
  caption: {
    position: 'absolute',
    left: spacing.md,
    right: spacing.md,
    bottom: spacing.md,
    minHeight: 22,
    alignItems: 'center',
    justifyContent: 'flex-end',
  },
  captionItem: { position: 'absolute', bottom: 0, left: 0, right: 0, alignItems: 'center' },
  captionText: { color: colors.onNight, textAlign: 'center' },
});
