import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Icon, type IconName } from '@/components';
import { pressFeedback, type PressState } from '@/components/interaction';
import { colors, iconSizes, MIN_TOUCH, radii, spacing, strokes } from '@/design';
import { ICON_OF, relativeTime, type NotificationView } from '@/domain/notifications';
import { useFocusVisible } from '@/platform';

export function statusNote(item: NotificationView): string | null {
  if (item.expired) return 'Caducada';
  return item.targetAvailable ? null : 'Ya no está disponible';
}

export function NotificationRow({
  item,
  now,
  onPress,
}: {
  item: NotificationView;
  now: Date;
  onPress: () => void;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  const unread = item.readAt === null;
  const note = statusNote(item);
  const when = relativeTime(item.updatedAt, now);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={[unread ? 'Sin leer' : null, item.title, item.body, when, note]
        .filter(Boolean)
        .join('. ')}
      onPress={onPress}
      testID={`notification-${item.id}`}
      {...focusProps}
      style={(state: PressState) => [
        styles.row,
        unread && styles.unread,
        pressFeedback(state, 0.99, focusVisible),
      ]}
    >
      <View style={styles.icon}>
        <Icon
          name={(ICON_OF[item.icon] ?? 'information-circle-outline') as IconName}
          size={iconSizes.sm}
          color={colors.onLilac}
        />
      </View>
      <View style={styles.text}>
        <AppText variant={unread ? 'title' : 'bodyStrong'}>{item.title}</AppText>
        <AppText variant="body" tone={unread ? 'default' : 'muted'}>
          {item.body}
        </AppText>
        <View style={styles.meta}>
          <AppText variant="caption" tone="muted">
            {when}
          </AppText>
          {note ? (
            <AppText variant="caption" tone="muted" testID={`notification-note-${item.id}`}>
              · {note}
            </AppText>
          ) : null}
        </View>
      </View>
      {unread ? <View style={styles.dot} testID={`notification-unread-${item.id}`} /> : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.md,
    minHeight: MIN_TOUCH,
    padding: spacing.md,
    borderRadius: radii.lg,
  },
  unread: {
    backgroundColor: colors.surface,
    borderWidth: strokes.hair,
    borderColor: colors.stroke,
  },
  icon: {
    width: spacing.huge,
    height: spacing.huge,
    borderRadius: radii.pill,
    backgroundColor: colors.lilac,
    alignItems: 'center',
    justifyContent: 'center',
  },
  text: { flex: 1, gap: spacing.xxs },
  meta: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  dot: {
    width: spacing.sm,
    height: spacing.sm,
    marginTop: spacing.sm,
    borderRadius: radii.pill,
    backgroundColor: colors.primary,
  },
});
