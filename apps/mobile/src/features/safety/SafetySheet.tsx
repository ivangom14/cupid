import type { ReactNode } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, useWindowDimensions, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppText, IconButton } from '@/components';
import { colors, CONTENT_MAX_WIDTH, radii, spacing } from '@/design';

interface Props {
  visible: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** Acciones principales: fijas bajo el contenido, visibles a 320×568. */
  footer?: ReactNode;
  /** Etiqueta «Demo» (acciones locales de la demostración). */
  demo?: boolean;
  testID?: string;
}

/**
 * Hoja inferior de las acciones de seguridad: cabecera con título y cierre, contenido con scroll y
 * pie fijo con las acciones. Cierra con el botón, el fondo, atrás (Android) o Escape (web).
 */
export function SafetySheet({ visible, title, onClose, children, footer, demo, testID }: Props) {
  const insets = useSafeAreaInsets();
  const { height } = useWindowDimensions();
  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      onRequestClose={onClose}
      statusBarTranslucent
      accessibilityViewIsModal
    >
      <View style={styles.backdrop}>
        <Pressable
          style={StyleSheet.absoluteFill}
          onPress={onClose}
          accessibilityRole="button"
          accessibilityLabel="Cerrar"
          testID={testID ? `${testID}-backdrop` : undefined}
        />
        <View
          style={[styles.sheet, { maxHeight: Math.round(height * 0.92) }]}
          testID={testID}
          accessibilityViewIsModal
        >
          <View style={styles.header}>
            <View style={styles.titleBox}>
              <AppText variant="h2" accessibilityRole="header">
                {title}
              </AppText>
              {demo ? (
                <AppText variant="overline" tone="muted" testID="safety-demo-tag">
                  Demo
                </AppText>
              ) : null}
            </View>
            <IconButton
              icon="close"
              label="Cerrar"
              size="sm"
              onPress={onClose}
              testID={testID ? `${testID}-close` : undefined}
            />
          </View>
          <ScrollView
            style={styles.body}
            contentContainerStyle={styles.bodyContent}
            keyboardShouldPersistTaps="handled"
          >
            {children}
          </ScrollView>
          {footer ? (
            <View style={[styles.footer, { paddingBottom: Math.max(insets.bottom, spacing.md) }]}>
              {footer}
            </View>
          ) : (
            <View style={{ height: Math.max(insets.bottom, spacing.md) }} />
          )}
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: colors.overlay, justifyContent: 'flex-end' },
  sheet: {
    alignSelf: 'center',
    width: '100%',
    maxWidth: CONTENT_MAX_WIDTH,
    backgroundColor: colors.surface,
    borderTopLeftRadius: radii.xl,
    borderTopRightRadius: radii.xl,
    paddingTop: spacing.lg,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: spacing.md,
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.sm,
  },
  titleBox: { flex: 1, gap: spacing.xxs },
  body: { flexGrow: 0 },
  bodyContent: { paddingHorizontal: spacing.lg, paddingBottom: spacing.md, gap: spacing.md },
  footer: {
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.md,
    gap: spacing.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
  },
});
