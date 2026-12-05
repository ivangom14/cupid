import { StyleSheet, Text, View } from 'react-native';

import { colors, radii, spacing, typography } from '@/design';

import { Button } from './Button';

interface Props {
  message?: string;
  onRetry: () => void;
}

export function ErrorState({ message = 'Algo ha salido mal.', onRetry }: Props) {
  return (
    <View style={styles.box} accessibilityRole="alert">
      <Text style={styles.title}>No hemos podido cargar los datos</Text>
      <Text style={styles.msg}>{message}</Text>
      <Button label="Reintentar" onPress={onRetry} variant="secondary" />
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.xxl,
    backgroundColor: colors.dangerSoft,
    borderRadius: radii.lg,
  },
  title: { ...typography.h2, color: colors.ink, textAlign: 'center' },
  msg: { ...typography.body, color: colors.inkMuted, textAlign: 'center' },
});
