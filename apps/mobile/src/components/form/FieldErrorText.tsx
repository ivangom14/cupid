import { StyleSheet, View } from 'react-native';

import { colors, spacing } from '@/design';

import { AppText } from '../AppText';
import { Icon } from '../Icon';

interface Props {
  message?: string | null;
  testID?: string;
}

/** Mensaje de error junto al campo. No usa solo el color: lleva icono y rol de alerta. */
export function FieldErrorText({ message, testID }: Props) {
  if (!message) return null;
  return (
    <View style={styles.row} accessibilityRole="alert" accessibilityLiveRegion="polite">
      <Icon name="alert-circle-outline" size={16} color={colors.onAccentSoft} />
      <AppText variant="caption" tone="onAccentSoft" style={styles.text} testID={testID}>
        {message}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs + 2 },
  text: { flex: 1 },
});
