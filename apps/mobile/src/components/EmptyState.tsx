import { StyleSheet, View } from 'react-native';

import { colors, radii, shadows, spacing, strokes } from '@/design';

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
      <View style={styles.art} aria-hidden>
        <ConnectorMark size={72} />
      </View>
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
  // Verbena: la ilustración vive en un disco lila con borde y sombra de pegatina.
  art: {
    width: 120,
    height: 120,
    borderRadius: radii.pill,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.lilac,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    transform: [{ rotate: '-4deg' }],
    ...shadows.stickerCorner,
  },
  center: { textAlign: 'center' },
});
