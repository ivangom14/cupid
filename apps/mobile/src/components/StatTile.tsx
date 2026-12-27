import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { colors, radii, spacing } from '@/design';

import { AppText } from './AppText';
import { Icon, type IconName } from './Icon';

interface Props {
  value: number | string;
  label: string;
  icon?: IconName;
  /** Símbolo propio en lugar de `icon` (p. ej. `FlechazoMark`). */
  leading?: ReactNode;
  /** Etiqueta opcional bajo el rótulo (p. ej. «Demo»). */
  tag?: string;
}

/** Cifra grande con rótulo. Sin borde: se apoya en un fondo suave. */
export function StatTile({ value, label, icon, leading, tag }: Props) {
  return (
    <View
      style={styles.tile}
      accessible
      accessibilityLabel={`${label}: ${value}${tag ? ` (${tag})` : ''}`}
    >
      <View style={styles.top}>
        {leading ??
          (icon ? <Icon name={icon} size={spacing.xl} color={colors.primaryInk} /> : null)}
        <AppText variant="h1" tone="primary">
          {value}
        </AppText>
      </View>
      <AppText variant="caption" tone="muted">
        {label}
      </AppText>
      {tag ? (
        <AppText variant="overline" tone="subtle">
          {tag}
        </AppText>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  tile: {
    flex: 1,
    backgroundColor: colors.backgroundAlt,
    borderRadius: radii.md,
    padding: spacing.md,
    gap: spacing.xs,
  },
  top: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
});
