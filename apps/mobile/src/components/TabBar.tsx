import type { BottomTabBarProps } from 'expo-router/js-tabs';
import { Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, CONTENT_MAX_WIDTH, fonts, radii, spacing, TAB_BAR_HEIGHT } from '@/design';
import { haptic } from '@/lib/haptics';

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
            <Pressable
              key={route.key}
              accessibilityRole="tab"
              accessibilityLabel={label}
              accessibilityState={{ selected: focused }}
              testID={options.tabBarButtonTestID ?? `tab-${route.name}`}
              onPress={onPress}
              onLongPress={() => emitter.emit({ type: 'tabLongPress', target: route.key })}
              style={(s: PressState) => [styles.item, pressFeedback(s, 0.94)]}
            >
              <View style={[styles.pill, focused && styles.pillActive]}>
                {options.tabBarIcon?.({ focused, color, size: 22 })}
              </View>
              <AppText
                variant="caption"
                style={[styles.label, { color }, focused && styles.labelActive]}
                numberOfLines={1}
              >
                {label}
              </AppText>
            </Pressable>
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
  pillActive: { backgroundColor: colors.primarySoft },
  label: { fontSize: 12, lineHeight: 16, textAlign: 'center' },
  labelActive: { fontFamily: fonts.bodyExtraBold },
});
