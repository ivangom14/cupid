import { StyleSheet, View } from 'react-native';

import { colors, radii, spacing } from '@/design';

import { AppText } from '../AppText';

interface Props {
  /** Paso actual, desde 1. */
  current: number;
  total: number;
  testID?: string;
}

const BAR_HEIGHT = 4;

/** «Paso N de M» con una barra fina. */
export function StepProgress({ current, total, testID }: Props) {
  const fraction = total > 0 ? Math.min(1, Math.max(0, current / total)) : 0;
  const text = `Paso ${current} de ${total}`;
  return (
    <View
      style={styles.wrap}
      accessibilityRole="progressbar"
      accessibilityLabel={text}
      accessibilityValue={{ min: 1, max: total, now: current }}
      testID={testID}
    >
      <AppText variant="caption" tone="muted">
        {text}
      </AppText>
      <View style={styles.track}>
        <View style={[styles.fill, { flexGrow: fraction }]} />
        <View style={{ flexGrow: 1 - fraction }} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs + 2 },
  track: {
    flexDirection: 'row',
    height: BAR_HEIGHT,
    borderRadius: radii.pill,
    backgroundColor: colors.primarySoft,
    overflow: 'hidden',
  },
  fill: { backgroundColor: colors.primary, borderRadius: radii.pill },
});
