import { StyleSheet, View } from 'react-native';

import { Button } from '@/components';
import { spacing } from '@/design';

import { openPublicPage, PUBLIC_PAGES } from './publicPages';

/** Enlaces a los textos públicos (se abren en el navegador). */
export function PublicLinks() {
  return (
    <View style={styles.list} testID="public-links">
      {PUBLIC_PAGES.map((page) => (
        <Button
          key={page.id}
          label={page.label}
          variant="ghost"
          accessibilityHint="Se abre en el navegador"
          onPress={() => openPublicPage(page.path)}
          testID={`public-${page.id}`}
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({ list: { gap: spacing.xs, alignItems: 'flex-start' } });
