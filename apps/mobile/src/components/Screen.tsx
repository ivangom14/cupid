import type { ReactNode } from 'react';
import { ScrollView, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, CONTENT_MAX_WIDTH, spacing } from '@/design';

import { useInTabs } from './tabsContext';

interface Props {
  children: ReactNode;
  /** false para diseños sin scroll (el contenido llena la pantalla). */
  scroll?: boolean;
  /** Cabecera fija (normalmente `ScreenHeader`); gestiona ella la zona segura superior. */
  header?: ReactNode;
  /** Zona fija bajo el contenido (acciones principales siempre visibles). Respeta la safe area. */
  footer?: ReactNode;
  /** Padding horizontal y separación entre bloques (por defecto sí). */
  padded?: boolean;
  /** Suma padding superior de zona segura cuando no hay `header` (por defecto sí). */
  padTop?: boolean;
  contentStyle?: StyleProp<ViewStyle>;
  /** Altura visible del área de contenido (sin cabecera ni footer), para ajustar tarjetas sin scroll. */
  onViewportHeight?: (height: number) => void;
  testID?: string;
}

/**
 * Contenedor de pantalla: zonas seguras, ancho máximo centrado y padding inferior correcto.
 * Dentro de las pestañas la barra inferior está en el flujo, así que el contenido nunca queda debajo.
 */
export function Screen({
  children,
  scroll = true,
  header,
  footer,
  padded = true,
  padTop = true,
  contentStyle,
  onViewportHeight,
  testID,
}: Props) {
  const insets = useSafeAreaInsets();
  const inTabs = useInTabs();
  const top = header ? 0 : padTop ? insets.top + spacing.lg : spacing.lg;
  const safeBottom = inTabs ? 0 : insets.bottom;
  const bottom = footer ? spacing.lg : safeBottom + spacing.xl;
  const body = [
    styles.content,
    padded && styles.padded,
    { paddingTop: top, paddingBottom: bottom },
    contentStyle,
  ];
  return (
    <View style={styles.root} testID={testID}>
      {header ? (
        <View style={{ paddingTop: insets.top }}>
          <View style={styles.headerBox}>{header}</View>
        </View>
      ) : null}
      {scroll ? (
        <ScrollView
          style={styles.flex}
          onLayout={(e) => onViewportHeight?.(e.nativeEvent.layout.height)}
          contentContainerStyle={body}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          {children}
        </ScrollView>
      ) : (
        <View
          style={[styles.flex, body]}
          onLayout={(e) => onViewportHeight?.(e.nativeEvent.layout.height)}
        >
          {children}
        </View>
      )}
      {footer ? (
        <View style={[styles.footer, { paddingBottom: safeBottom + spacing.md }]}>
          <View style={styles.footerBox}>{footer}</View>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  flex: { flex: 1 },
  headerBox: {
    width: '100%',
    maxWidth: CONTENT_MAX_WIDTH,
    alignSelf: 'center',
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.md,
    paddingBottom: spacing.sm,
  },
  content: { width: '100%', maxWidth: CONTENT_MAX_WIDTH, alignSelf: 'center', flexGrow: 1 },
  footer: {
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
    backgroundColor: colors.background,
    paddingTop: spacing.md,
  },
  footerBox: {
    width: '100%',
    maxWidth: CONTENT_MAX_WIDTH,
    alignSelf: 'center',
    paddingHorizontal: spacing.lg,
    gap: spacing.sm,
  },
  padded: { paddingHorizontal: spacing.lg, gap: spacing.lg },
});
