import { useRouter } from 'expo-router';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, FieldErrorText, Screen } from '@/components';
import { spacing } from '@/design';

interface Props {
  title: string;
  children: ReactNode;
  /** Acción principal fija (opcional). */
  primary?: {
    label: string;
    onPress: () => void;
    loading?: boolean;
    disabled?: boolean;
    testID?: string;
    /** `danger` para acciones irreversibles. */
    variant?: 'primary' | 'danger';
  };
  error?: string | null;
  testID?: string;
}

/** Marco de las pantallas de cuenta: volver, título y acción principal en el footer. */
export function AccountPage({ title, children, primary, error, testID }: Props) {
  const router = useRouter();
  const back = () => (router.canGoBack() ? router.back() : router.replace('/account'));
  const footer = primary ? (
    <>
      <FieldErrorText message={error} testID="form-error" />
      <Button
        label={primary.label}
        onPress={primary.onPress}
        loading={primary.loading}
        disabled={primary.disabled}
        variant={primary.variant ?? 'primary'}
        size="lg"
        testID={primary.testID ?? 'primary-action'}
      />
    </>
  ) : undefined;
  return (
    <Screen
      footer={footer}
      testID={testID}
      header={
        <View style={styles.header}>
          <Button
            label="Atrás"
            variant="ghost"
            icon="chevron-back"
            onPress={back}
            testID="account-back"
          />
          <AppText variant="h1" accessibilityRole="header">
            {title}
          </AppText>
        </View>
      }
    >
      {children}
    </Screen>
  );
}

const styles = StyleSheet.create({ header: { gap: spacing.xs, alignItems: 'flex-start' } });
