import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, View } from 'react-native';

// Importaciones directas (no del índice de componentes) para evitar un ciclo con `ScreenHeader`.
import { AppText } from '@/components/AppText';
import { Icon } from '@/components/Icon';
import { pressFeedback, type PressState } from '@/components/interaction';
import { useInTabs } from '@/components/tabsContext';
import { useDataSourceKind, useRepositories } from '@/data/DataSourceProvider';
import { colors, countBadge, fonts, iconSizes, MIN_TOUCH, radii, spacing } from '@/design';
import { badgeLabel, bellLabel } from '@/domain/notifications';
import { useFocusVisible } from '@/platform';

import { useUnreadCount } from './hooks';

function Bell() {
  const router = useRouter();
  const { data } = useUnreadCount();
  const { focusVisible, focusProps } = useFocusVisible();
  const count = data?.unreadCount ?? 0;
  const capped = data?.unreadCapped ?? false;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={bellLabel(count, capped)}
      onPress={() => router.push('/notifications')}
      testID="notification-bell"
      {...focusProps}
      style={(state: PressState) => [styles.button, pressFeedback(state, 0.94, focusVisible)]}
    >
      <Icon name="notifications-outline" size={iconSizes.md} color={colors.ink} />
      {count > 0 || capped ? (
        <View style={styles.badge} testID="notification-bell-badge">
          <AppText variant="caption" tone="onPrimary" style={styles.badgeText}>
            {badgeLabel(count, capped)}
          </AppText>
        </View>
      ) : null}
    </Pressable>
  );
}

function AccountBell() {
  return useRepositories().notifications ? <Bell /> : null;
}

/** Campana de las pantallas de pestañas. Solo cuentas: en la demo no existe ni llama a la API. */
export function NotificationBell() {
  const inTabs = useInTabs();
  const source = useDataSourceKind();
  return inTabs && source === 'api' ? <AccountBell /> : null;
}

const styles = StyleSheet.create({
  button: {
    width: MIN_TOUCH,
    height: MIN_TOUCH,
    borderRadius: radii.pill,
    alignItems: 'center',
    justifyContent: 'center',
  },
  badge: {
    position: 'absolute',
    top: spacing.xs,
    right: spacing.xxs,
    minWidth: countBadge.size,
    height: countBadge.size,
    paddingHorizontal: spacing.xs,
    borderRadius: radii.pill,
    backgroundColor: colors.accentPressed,
    alignItems: 'center',
    justifyContent: 'center',
  },
  badgeText: {
    fontSize: countBadge.fontSize,
    lineHeight: countBadge.lineHeight,
    fontFamily: fonts.bodyExtraBold,
  },
});
