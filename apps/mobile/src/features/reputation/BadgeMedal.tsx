import { useEffect } from 'react';
import { StyleSheet, View } from 'react-native';
import Animated, {
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withSequence,
  withTiming,
} from 'react-native-reanimated';

import { AppText, Icon } from '@/components';
import { colors, motion, radii, shadows, spacing, strokes } from '@/design';
import type { BadgeView } from '@/domain/reputation';
import { useReducedMotion } from '@/lib/motion';

import { badgeIcon } from './parts';

export type MedalState = 'earned' | 'next' | 'locked';

const SIZE = { sm: 56, md: 72, lg: 96 } as const;
const GLYPH = { sm: 24, md: 30, lg: 40 } as const;

/**
 * Medalla de insignia (R3): las conseguidas son pegatinas limón con borde de tinta (el limón se
 * reserva a los logros); la siguiente, borde mandarina discontinuo; el resto, en gris con candado.
 * `fresh` = recién conseguida: entra con un pequeño giro de pegatina (nada con «reducir movimiento»).
 */
export function BadgeMedal({
  badge,
  state,
  size = 'sm',
  fresh,
  delay = 0,
}: {
  badge: Pick<BadgeView, 'icon'>;
  state: MedalState;
  size?: keyof typeof SIZE;
  fresh?: boolean;
  delay?: number;
}) {
  const reduced = useReducedMotion();
  const run = Boolean(fresh) && !reduced;
  const v = useSharedValue(run ? 0 : 1);
  useEffect(() => {
    if (!run) return;
    v.value = withDelay(
      delay,
      withSequence(
        withTiming(1.1, { duration: motion.base }),
        withTiming(1, { duration: motion.fast }),
      ),
    );
  }, [run, delay, v]);
  const anim = useAnimatedStyle(() => ({
    transform: [{ scale: v.value === 0 ? 0.6 : v.value }, { rotate: `${(1 - v.value) * -12}deg` }],
  }));
  const px = SIZE[size];
  const look = state === 'earned' ? styles.earned : state === 'next' ? styles.next : styles.locked;
  const color =
    state === 'earned' ? colors.onLime : state === 'next' ? colors.primaryInk : colors.inkSubtle;
  return (
    <Animated.View
      aria-hidden
      style={[styles.medal, look, { width: px, height: px }, anim]}
      testID={`medal-${state}`}
    >
      <Icon
        name={state === 'locked' ? 'lock-closed-outline' : badgeIcon(badge.icon)}
        size={GLYPH[size]}
        color={color}
      />
    </Animated.View>
  );
}

/** Medalla con su nombre debajo (vitrina y cuadrícula). */
export function BadgeTile({
  badge,
  state,
  size = 'sm',
  caption,
  fresh,
  delay,
}: {
  badge: Pick<BadgeView, 'icon' | 'name'>;
  state: MedalState;
  size?: keyof typeof SIZE;
  caption?: string;
  fresh?: boolean;
  delay?: number;
}) {
  return (
    <View style={styles.tile}>
      <BadgeMedal badge={badge} state={state} size={size} fresh={fresh} delay={delay} />
      <AppText variant="caption" style={styles.center} numberOfLines={3}>
        {caption ?? badge.name}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  medal: {
    borderRadius: radii.pill,
    alignItems: 'center',
    justifyContent: 'center',
  },
  earned: {
    backgroundColor: colors.lime,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    ...shadows.stickerCorner,
  },
  next: {
    backgroundColor: colors.surface,
    borderWidth: strokes.ink,
    borderColor: colors.primaryInk,
    borderStyle: 'dashed',
  },
  locked: {
    backgroundColor: colors.surfaceRaised,
    borderWidth: strokes.ink,
    borderColor: colors.inkSubtle,
    borderStyle: 'dashed',
  },
  tile: { flex: 1, alignItems: 'center', gap: spacing.xs },
  center: { textAlign: 'center' },
});
