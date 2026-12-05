import { StyleSheet, Text, View } from 'react-native';

import { colors, spacing, typography } from '@/design';

import { Button } from './Button';

interface Props {
  title: string;
  message?: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function EmptyState({ title, message, actionLabel, onAction }: Props) {
  return (
    <View style={styles.box} accessibilityRole="summary">
      <Text style={styles.title}>{title}</Text>
      {message ? <Text style={styles.msg}>{message}</Text> : null}
      {actionLabel && onAction ? <Button label={actionLabel} onPress={onAction} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { alignItems: 'center', gap: spacing.md, padding: spacing.xxl },
  title: { ...typography.h2, color: colors.ink, textAlign: 'center' },
  msg: { ...typography.body, color: colors.inkMuted, textAlign: 'center' },
});
