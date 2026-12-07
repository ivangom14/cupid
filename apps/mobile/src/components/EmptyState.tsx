import { StyleSheet, View } from 'react-native';

import { spacing } from '@/design';

import { AppText } from './AppText';
import { Button } from './Button';
import { ConnectorMark } from './ConnectorMark';

interface Props {
  title: string;
  message?: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function EmptyState({ title, message, actionLabel, onAction }: Props) {
  return (
    <View style={styles.box} accessibilityRole="summary">
      <ConnectorMark size={88} />
      <AppText variant="h2" style={styles.center}>
        {title}
      </AppText>
      {message ? (
        <AppText tone="muted" style={styles.center}>
          {message}
        </AppText>
      ) : null}
      {actionLabel && onAction ? <Button label={actionLabel} onPress={onAction} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { alignItems: 'center', gap: spacing.md, padding: spacing.xxl },
  center: { textAlign: 'center' },
});
