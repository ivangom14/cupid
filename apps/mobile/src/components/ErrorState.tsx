import { StyleSheet, View } from 'react-native';

import { colors, radii, spacing } from '@/design';

import { AppText } from './AppText';
import { Button } from './Button';
import { Icon } from './Icon';

interface Props {
  message?: string;
  onRetry: () => void;
}

export function ErrorState({ message = 'Algo ha salido mal.', onRetry }: Props) {
  return (
    <View style={styles.box} accessibilityRole="alert">
      <Icon name="alert-circle-outline" size={32} color={colors.danger} />
      <AppText variant="h2" style={styles.center}>
        No hemos podido cargar los datos
      </AppText>
      <AppText tone="muted" style={styles.center}>
        {message}
      </AppText>
      <Button label="Reintentar" onPress={onRetry} variant="secondary" icon="refresh" />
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
  center: { textAlign: 'center' },
});
