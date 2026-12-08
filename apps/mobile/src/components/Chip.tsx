import { Pressable, StyleSheet, View } from 'react-native';

import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import { useFocusVisible } from '@/platform';

import { AppText } from './AppText';
import { Icon, type IconName } from './Icon';
import { pressFeedback, type PressState } from './interaction';

interface Props {
  label: string;
  icon?: IconName;
  /** Con onPress el chip es seleccionable. */
  onPress?: () => void;
  selected?: boolean;
  tone?: 'neutral' | 'primary' | 'accent' | 'lime' | 'outline';
  size?: 'sm' | 'md';
  testID?: string;
}

const tones = {
  neutral: { bg: colors.primarySoft, fg: colors.primary },
  primary: { bg: colors.primary, fg: colors.onPrimary },
  accent: { bg: colors.accentSoft, fg: colors.onAccentSoft },
  lime: { bg: colors.lime, fg: colors.onLime },
  outline: { bg: 'transparent', fg: colors.inkMuted, border: colors.border },
} as const;

export function Chip({
  label,
  icon,
  onPress,
  selected,
  tone = 'neutral',
  size = 'md',
  testID,
}: Props) {
  const base = tones[tone];
  const { focusVisible, focusProps } = useFocusVisible();
  const t: { bg: string; fg: string; border?: string } = selected
    ? tones.primary
    : onPress && tone === 'neutral'
      ? { bg: colors.surface, fg: colors.ink, border: colors.border }
      : base;
  const body = (
    <>
      {icon ? <Icon name={icon} size={size === 'sm' ? 14 : 16} color={t.fg} /> : null}
      <AppText variant="caption" style={[styles.text, { color: t.fg }]}>
        {label}
      </AppText>
    </>
  );
  const box = [
    styles.chip,
    size === 'sm' ? styles.sm : styles.md,
    { backgroundColor: t.bg },
    t.border ? { borderWidth: 1.5, borderColor: t.border } : null,
  ];
  if (!onPress) {
    return (
      <View style={box} testID={testID}>
        {body}
      </View>
    );
  }
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      aria-selected={!!selected}
      onPress={onPress}
      hitSlop={{ top: spacing.xxs, bottom: spacing.xxs }}
      testID={testID}
      {...focusProps}
      style={(state: PressState) => [box, styles.touch, pressFeedback(state, 0.95, focusVisible)]}
    >
      {body}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs + 2,
    borderRadius: radii.pill,
    alignSelf: 'flex-start',
  },
  sm: { paddingHorizontal: spacing.sm + 2, paddingVertical: spacing.xs },
  md: { paddingHorizontal: spacing.md, paddingVertical: spacing.xs + 3 },
  // 40 px visibles + 2 px de zona extra por arriba y abajo = 44 px de objetivo táctil.
  touch: { minHeight: MIN_TOUCH - spacing.xs, justifyContent: 'center' },
  text: { fontSize: 13, lineHeight: 18 },
});
