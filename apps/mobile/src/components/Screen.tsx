import type { ReactNode } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, spacing } from '@/design';

interface Props {
  children: ReactNode;
  /** Use false for non-scrolling layouts. */
  scroll?: boolean;
  /** Add top safe-area padding (screens without a header). */
  padTop?: boolean;
}

export function Screen({ children, scroll = true, padTop = true }: Props) {
  const insets = useSafeAreaInsets();
  const padding = { paddingTop: padTop ? insets.top + spacing.lg : spacing.lg };
  if (!scroll) {
    return <View style={[styles.root, styles.content, padding]}>{children}</View>;
  }
  return (
    <ScrollView
      style={styles.root}
      contentContainerStyle={[styles.content, padding]}
      keyboardShouldPersistTaps="handled"
    >
      {children}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  content: {
    padding: spacing.lg,
    paddingBottom: spacing.huge,
    gap: spacing.lg,
    width: '100%',
    maxWidth: 640,
    alignSelf: 'center',
  },
});
