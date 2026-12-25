import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { spacing } from '@/design';
import { NotificationBell } from '@/features/notifications/NotificationBell';

import { AppText } from './AppText';
import { DemoBadge } from './DemoBadge';
import { Logo } from './Logo';

interface Props {
  title?: string;
  right?: ReactNode;
  showLogo?: boolean;
}

export function ScreenHeader({ title, right, showLogo }: Props) {
  return (
    <View style={styles.wrap}>
      <View style={styles.row}>
        {showLogo ? (
          <Logo size={84} />
        ) : title ? (
          <AppText variant="h1" accessibilityRole="header" style={styles.title} numberOfLines={1}>
            {title}
          </AppText>
        ) : (
          <View style={styles.title} />
        )}
        <View style={styles.right}>
          {right}
          <NotificationBell />
          <DemoBadge />
        </View>
      </View>
      {showLogo && title ? (
        <AppText variant="h2" accessibilityRole="header">
          {title}
        </AppText>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  title: { flex: 1 },
  right: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
});
