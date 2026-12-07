import { useEffect, useRef, useState } from 'react';
import { StyleSheet } from 'react-native';
import Animated, {
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withSequence,
  withTiming,
} from 'react-native-reanimated';

import { AppText, ConnectorMark } from '@/components';
import { colors, radii, shadows, spacing } from '@/design';
import { useReducedMotion } from '@/lib/motion';

/** Duración total del momento (ms); siempre ≤ 900. */
export const FLECHAZO_DURATION = 880;

interface Props {
  /** Cambia en cada ¡Flechazo! para relanzar el momento. 0 = nada que mostrar. */
  trigger: number;
}

/**
 * Momento «¡Flechazo!»: la flecha une a las dos personas. Es la recomendación del Cupido, no un match.
 * No captura toques (la siguiente tarjeta es usable de inmediato).
 */
export function FlechazoMoment({ trigger }: Props) {
  const reduced = useReducedMotion();
  const [hiddenFor, setHiddenFor] = useState(0);
  const progress = useSharedValue(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (trigger === 0) return;
    progress.set(0);
    progress.set(
      withSequence(
        withTiming(1, { duration: reduced ? 150 : 220 }),
        withDelay(reduced ? 400 : 420, withTiming(0, { duration: reduced ? 150 : 240 })),
      ),
    );
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setHiddenFor(trigger), FLECHAZO_DURATION);
  }, [trigger, progress, reduced]);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  const style = useAnimatedStyle(() => ({
    opacity: progress.get(),
    transform: [{ scale: reduced ? 1 : 0.85 + 0.15 * progress.get() }],
  }));

  if (trigger === 0 || hiddenFor === trigger) return null;
  return (
    <Animated.View
      style={[styles.wrap, style]}
      pointerEvents="none"
      accessibilityLiveRegion="polite"
      testID="flechazo-moment"
    >
      <ConnectorMark size={104} />
      <AppText variant="h2" tone="primary">
        ¡Flechazo!
      </AppText>
      <AppText variant="caption" tone="muted">
        Tu recomendación cuenta
      </AppText>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    position: 'absolute',
    alignSelf: 'center',
    top: '30%',
    alignItems: 'center',
    gap: spacing.xs,
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.lg,
    borderRadius: radii.lg,
    backgroundColor: colors.surface,
    ...shadows.floating,
  },
});
