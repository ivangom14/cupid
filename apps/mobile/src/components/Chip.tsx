import { Pressable, StyleSheet, Text, View } from 'react-native';

import { colors, MIN_TOUCH, radii, spacing, typography } from '@/design';

interface Props {
  label: string;
  /** Provide onPress to make the chip selectable. */
  onPress?: () => void;
  selected?: boolean;
  tone?: 'neutral' | 'primary' | 'accent' | 'lime';
  testID?: string;
}

const tones = {
  neutral: { bg: colors.primarySoft, fg: colors.primary },
  primary: { bg: colors.primary, fg: colors.onPrimary },
  accent: { bg: colors.accentSoft, fg: '#A8400F' },
  lime: { bg: colors.lime, fg: colors.ink },
} as const;

export function Chip({ label, onPress, selected, tone = 'neutral', testID }: Props) {
  const t = selected ? tones.primary : tones[tone];
  if (!onPress) {
    return (
      <View style={[styles.chip, { backgroundColor: t.bg }]} testID={testID}>
        <Text style={[styles.text, { color: t.fg }]}>{label}</Text>
      </View>
    );
  }
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ selected: !!selected }}
      onPress={onPress}
      testID={testID}
      style={[
        styles.chip,
        styles.touch,
        { backgroundColor: selected ? colors.primary : colors.surface },
        !selected && { borderWidth: 1.5, borderColor: colors.border },
      ]}
    >
      <Text style={[styles.text, { color: selected ? colors.onPrimary : colors.ink }]}>
        {label}
      </Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  chip: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radii.pill,
    alignSelf: 'flex-start',
  },
  touch: { minHeight: MIN_TOUCH, justifyContent: 'center' },
  text: { ...typography.caption, fontWeight: '700' },
});
