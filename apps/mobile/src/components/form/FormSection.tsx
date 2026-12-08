import { useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { colors, MIN_TOUCH, spacing } from '@/design';
import { useFocusVisible } from '@/platform';

import { AppText } from '../AppText';
import { Icon } from '../Icon';
import { pressFeedback, type PressState } from '../interaction';

interface Props {
  title: string;
  description?: string;
  children: ReactNode;
  /** Sección plegable: la cabecera es un botón con `expanded`. */
  collapsible?: boolean;
  defaultOpen?: boolean;
  /** Texto breve a la derecha de la cabecera (p. ej. «2 elegidos»). */
  badge?: string;
  testID?: string;
}

/** Bloque del formulario con título «overline». */
export function FormSection({
  title,
  description,
  children,
  collapsible,
  defaultOpen = false,
  badge,
  testID,
}: Props) {
  const [open, setOpen] = useState(defaultOpen);
  const { focusVisible, focusProps } = useFocusVisible();
  const expanded = !collapsible || open;
  return (
    <View style={styles.wrap} testID={testID}>
      {collapsible ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={title}
          aria-expanded={expanded}
          onPress={() => setOpen((v) => !v)}
          {...focusProps}
          style={(state: PressState) => [styles.header, pressFeedback(state, 0.99, focusVisible)]}
        >
          <AppText variant="overline" tone="subtle" style={styles.flex}>
            {title}
          </AppText>
          {badge ? (
            <AppText variant="caption" tone="primary">
              {badge}
            </AppText>
          ) : null}
          <Icon
            name={expanded ? 'chevron-down' : 'chevron-forward'}
            size={18}
            color={colors.inkSubtle}
          />
        </Pressable>
      ) : (
        <View style={styles.titleRow}>
          <AppText variant="overline" tone="subtle" accessibilityRole="header" style={styles.flex}>
            {title}
          </AppText>
          {badge ? (
            <AppText variant="caption" tone="primary">
              {badge}
            </AppText>
          ) : null}
        </View>
      )}
      {description ? (
        <AppText variant="caption" tone="muted">
          {description}
        </AppText>
      ) : null}
      {expanded ? <View style={styles.body}>{children}</View> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  flex: { flex: 1 },
  header: {
    minHeight: MIN_TOUCH,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  body: { gap: spacing.md },
});
