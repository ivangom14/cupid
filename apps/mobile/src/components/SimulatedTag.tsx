import { StyleSheet, View } from 'react-native';

import { colors, radii, spacing } from '@/design';

import { AppText } from './AppText';

/** Etiqueta pequeña para métricas o perfiles sintéticos («Ejemplo» / «Simulado»). */
export function SimulatedTag({ label = 'Ejemplo' }: { label?: 'Ejemplo' | 'Simulado' }) {
  return (
    <View style={styles.tag}>
      <AppText variant="overline" tone="onAccentSoft" style={styles.text}>
        {label}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  tag: {
    alignSelf: 'flex-start',
    backgroundColor: colors.accentSoft,
    paddingHorizontal: spacing.sm,
    paddingVertical: 2,
    borderRadius: radii.pill,
  },
  text: { fontSize: 12, lineHeight: 16, letterSpacing: 0.4 },
});
