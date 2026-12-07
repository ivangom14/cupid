import { useEffect } from 'react';
import { StyleSheet, View } from 'react-native';
import Animated, {
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withTiming,
} from 'react-native-reanimated';

import { colors, radii, spacing } from '@/design';
import { useReducedMotion } from '@/lib/motion';

import { AppText } from './AppText';

/** Carga con «esqueleto» pulsante (estático con «reducir movimiento»). */
export function LoadingState({ label = 'Cargando…' }: { label?: string }) {
  const reduced = useReducedMotion();
  const pulse = useSharedValue(1);
  useEffect(() => {
    if (reduced) {
      pulse.set(1);
      return;
    }
    pulse.set(withRepeat(withTiming(0.45, { duration: 800 }), -1, true));
  }, [reduced, pulse]);
  const animated = useAnimatedStyle(() => ({ opacity: pulse.value }));

  return (
    <View style={styles.box} accessibilityRole="progressbar" accessibilityLabel={label}>
      <Animated.View style={[styles.skeleton, animated]}>
        <View style={styles.avatar} />
        <View style={styles.lines}>
          <View style={[styles.line, styles.lineWide]} />
          <View style={[styles.line, styles.lineNarrow]} />
        </View>
      </Animated.View>
      <AppText variant="caption" tone="muted">
        {label}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { alignItems: 'center', gap: spacing.md, padding: spacing.xxxl },
  skeleton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    width: '100%',
    maxWidth: 280,
  },
  avatar: { width: 56, height: 56, borderRadius: radii.pill, backgroundColor: colors.primaryLine },
  lines: { flex: 1, gap: spacing.sm },
  line: { height: 12, borderRadius: radii.pill, backgroundColor: colors.primaryLine },
  lineWide: { width: '90%' },
  lineNarrow: { width: '55%', backgroundColor: colors.primarySoft },
});
