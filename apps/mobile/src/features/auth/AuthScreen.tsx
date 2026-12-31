import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, FieldErrorText, Logo, Screen } from '@/components';
import { spacing } from '@/design';

interface Props {
  title: string;
  subtitle?: string;
  children: ReactNode;
  /** Acción principal (siempre visible en el footer). */
  primary?: {
    label: string;
    onPress: () => void;
    loading?: boolean;
    disabled?: boolean;
    testID?: string;
  };
  /** Acciones secundarias bajo la principal. */
  secondary?: { label: string; onPress: () => void; testID?: string }[];
  /** Contenido del footer justo antes de la acción principal (p. ej. un separador). */
  beforePrimary?: ReactNode;
  /** Error general del formulario (ya traducido). */
  error?: string | null;
  showLogo?: boolean;
  testID?: string;
}

/** Estructura común de las pantallas de acceso: título, contenido y acciones fijas en el footer. */
export function AuthScreen({
  title,
  subtitle,
  children,
  primary,
  secondary,
  beforePrimary,
  error,
  showLogo = true,
  testID,
}: Props) {
  const footer =
    primary || secondary?.length ? (
      <>
        <FieldErrorText message={error} testID="form-error" />
        {beforePrimary}
        {primary ? (
          <Button
            label={primary.label}
            onPress={primary.onPress}
            loading={primary.loading}
            disabled={primary.disabled}
            size="lg"
            testID={primary.testID ?? 'primary-action'}
          />
        ) : null}
        {secondary?.map((s) => (
          <Button
            key={s.label}
            label={s.label}
            variant="ghost"
            onPress={s.onPress}
            testID={s.testID}
          />
        ))}
      </>
    ) : undefined;
  return (
    <Screen footer={footer} testID={testID}>
      <View style={styles.head}>
        {showLogo ? <Logo size={96} /> : null}
        <AppText variant="h1" accessibilityRole="header">
          {title}
        </AppText>
        {subtitle ? (
          <AppText variant="body" tone="muted">
            {subtitle}
          </AppText>
        ) : null}
      </View>
      {children}
    </Screen>
  );
}

const styles = StyleSheet.create({ head: { gap: spacing.sm } });
