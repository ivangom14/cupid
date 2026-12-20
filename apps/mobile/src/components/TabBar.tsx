import type { BottomTabBarProps } from 'expo-router/js-tabs';
import {
  Pressable,
  type PressableProps,
  type StyleProp,
  StyleSheet,
  View,
  type ViewStyle,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, CONTENT_MAX_WIDTH, fonts, radii, spacing, TAB_BAR_HEIGHT } from '@/design';
import { haptic } from '@/lib/haptics';
import { useFocusVisible } from '@/platform';

import { AppText } from './AppText';
import { pressFeedback, type PressState } from './interaction';

/**
 * Barra inferior propia. Causa raíz del recorte en iPhone Safari: la barra por defecto fija una altura
 * y deja el texto a 1 línea sin `lineHeight`, y la página usaba `100vh` (que incluye la zona bajo la
 * barra de Safari). Aquí la altura es AUTOMÁTICA (contenido + inset inferior real de
 * `useSafeAreaInsets`, que en web sale de `env(safe-area-inset-bottom)` gracias a `viewport-fit=cover`)
 * y las etiquetas tienen `lineHeight` explícito. La barra va en el flujo, nunca encima del contenido.
 */
export function TabBar({ state, descriptors, emitter, navigateToTab }: BottomTabBarProps) {
  const insets = useSafeAreaInsets();
  const visible = state.routes.filter((route) => {
    const options = descriptors[route.key]?.options as { href?: unknown } | undefined;
    return options?.href !== null;
  });

  return (
    <View
      style={[styles.bar, { paddingBottom: Math.max(insets.bottom, spacing.sm) }]}
      accessibilityRole="tablist"
    >
      <View style={styles.inner}>
        {visible.map((route) => {
          const options = descriptors[route.key]?.options;
          if (!options) return null;
          const focused = state.routes[state.index]?.key === route.key;
          const badge = options.tabBarBadge;
          const hasBadge = typeof badge === 'string' || typeof badge === 'number';
          const label =
            typeof options.tabBarLabel === 'string'
              ? options.tabBarLabel
              : (options.title ?? route.name);
          const color = focused ? colors.primary : colors.inkMuted;
          const onPress = () => {
            const event = emitter.emit({
              type: 'tabPress',
              target: route.key,
              canPreventDefault: true,
            });
            if (!focused && !event.defaultPrevented) {
              haptic('selection');
              navigateToTab(route.key);
            }
          };
          return (
            <TabButton
              key={route.key}
              accessibilityRole="tab"
              accessibilityLabel={hasBadge ? `${label}, ${badgeSpeech(badge)}` : label}
              aria-selected={focused}
              testID={options.tabBarButtonTestID ?? `tab-${route.name}`}
              onPress={onPress}
              onLongPress={() => emitter.emit({ type: 'tabLongPress', target: route.key })}
              style={styles.item}
            >
              <View style={[styles.pill, focused && styles.pillActive]}>
                {options.tabBarIcon?.({ focused, color, size: 22 })}
                {hasBadge ? (
                  <View style={styles.badge} testID={`tab-badge-${route.name}`}>
                    <AppText variant="caption" tone="onPrimary" style={styles.badgeText}>
                      {String(badge)}
                    </AppText>
                  </View>
                ) : null}
              </View>
              <AppText
                variant="caption"
                style={[styles.label, { color }, focused && styles.labelActive]}
                numberOfLines={1}
              >
                {label}
              </AppText>
            </TabButton>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    backgroundColor: colors.surface,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingTop: spacing.xs + 2,
    paddingHorizontal: spacing.sm,
  },
  inner: {
    flexDirection: 'row',
    width: '100%',
    maxWidth: CONTENT_MAX_WIDTH,
    alignSelf: 'center',
    minHeight: TAB_BAR_HEIGHT - spacing.sm,
  },
  item: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 2, paddingVertical: 2 },
  pill: {
    width: 60,
    height: 30,
    borderRadius: radii.pill,
    alignItems: 'center',
    justifyContent: 'center',
  },
  badge: {
    position: 'absolute',
    top: -2,
    right: spacing.sm,
    minWidth: 18,
    height: 18,
    paddingHorizontal: spacing.xs,
    borderRadius: radii.pill,
    backgroundColor: colors.accentPressed,
    alignItems: 'center',
    justifyContent: 'center',
  },
  badgeText: { fontSize: 11, lineHeight: 14, fontFamily: fonts.bodyExtraBold },
  pillActive: { backgroundColor: colors.primarySoft },
  label: { fontSize: 12, lineHeight: 16, textAlign: 'center' },
  labelActive: { fontFamily: fonts.bodyExtraBold },
});

/** «3» → «3 sin leer»; «9+» → «más de 9 sin leer» (lectores de pantalla). */
function badgeSpeech(badge: string | number | undefined): string {
  return badge === '9+' ? 'más de 9 sin leer' : `${badge} sin leer`;
}

/** Pestaña con anillo de foco solo para teclado (nunca al tocar). */
function TabButton({ style, ...props }: PressableProps & { style: StyleProp<ViewStyle> }) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      {...props}
      {...focusProps}
      style={(s: PressState) => [style, pressFeedback(s, 0.94, focusVisible)]}
    />
  );
}
