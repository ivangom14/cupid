import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components';
import { colors, levelColors, radii, spacing, strokes } from '@/design';
import { LEVEL_COUNT, type LevelId } from '@/domain/reputation';

const NODE = 36;
const LEVEL_IDS: LevelId[] = [1, 2, 3, 4, 5, 6];

/** Los 6 niveles en línea con «Tú» en el actual (decorativo: la tarjeta lleva la etiqueta). */
export function PathTrack({ level }: { level: LevelId }) {
  const done = ((level - 1) / (LEVEL_COUNT - 1)) * 100;
  return (
    <View style={styles.track} aria-hidden testID="path-track">
      <View style={styles.line}>
        <View style={[styles.lineDone, { width: `${done}%` }]} />
      </View>
      {LEVEL_IDS.map((l) => {
        const state = l < level ? 'done' : l === level ? 'current' : 'locked';
        return (
          <View key={l} style={styles.node}>
            <View
              style={[
                styles.dot,
                state === 'locked'
                  ? styles.locked
                  : { backgroundColor: levelColors[l].bg, borderColor: colors.stroke },
                state === 'current' && styles.current,
              ]}
            >
              <AppText
                variant="label"
                style={{ color: state === 'locked' ? colors.inkSubtle : levelColors[l].fg }}
              >
                {l}
              </AppText>
            </View>
            {state === 'current' ? (
              <AppText variant="caption" tone="primary">
                Tú
              </AppText>
            ) : null}
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  track: { flexDirection: 'row', justifyContent: 'space-between', paddingHorizontal: spacing.xxs },
  line: {
    position: 'absolute',
    top: NODE / 2 - strokes.bold / 2,
    left: NODE / 2,
    right: NODE / 2,
    height: strokes.bold,
    borderRadius: radii.pill,
    backgroundColor: colors.border,
  },
  lineDone: { height: '100%', borderRadius: radii.pill, backgroundColor: colors.primary },
  node: { alignItems: 'center', gap: spacing.xxs, width: NODE },
  dot: {
    width: NODE,
    height: NODE,
    borderRadius: radii.pill,
    borderWidth: strokes.ink,
    alignItems: 'center',
    justifyContent: 'center',
  },
  current: { borderWidth: strokes.bold, transform: [{ scale: 1.12 }] },
  locked: {
    backgroundColor: colors.surfaceRaised,
    borderColor: colors.inkSubtle,
    borderStyle: 'dashed',
  },
});
