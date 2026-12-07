import { StyleSheet, View, type StyleProp, type ViewProps, type ViewStyle } from 'react-native';

import { colors, radii, shadows, spacing } from '@/design';

interface Props extends ViewProps {
  style?: StyleProp<ViewStyle>;
  /** Padding interior (por defecto sí). */
  padded?: boolean;
}

export function Card({ style, padded = true, ...rest }: Props) {
  return <View style={[styles.card, padded && styles.padded, style]} {...rest} />;
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.border,
    ...shadows.soft,
  },
  padded: { padding: spacing.lg },
});
