import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, Chip, FieldErrorText } from '@/components';
import { spacing } from '@/design';
import type { AuthProvider } from '@/domain/auth';
import { useAuth } from '@/session/authContext';
import { useSubmit } from '@/features/auth/useSubmit';

import { AccountPage } from './AccountPage';

const PROVIDERS: AuthProvider[] = ['apple', 'google'];
const PROVIDER_NAME: Record<AuthProvider, string> = { apple: 'Apple', google: 'Google' };

/** Cuenta y seguridad (`/account`). */
export function AccountScreen() {
  const router = useRouter();
  const { account, providers, linkProvider, unlinkProvider, signOut } = useAuth();
  const { busy, error, run } = useSubmit();
  const [working, setWorking] = useState<AuthProvider | null>(null);
  if (!account) return null;

  const linked = (p: AuthProvider) => account.methods.identities.find((i) => i.provider === p);
  const change = async (p: AuthProvider, action: 'link' | 'unlink') => {
    setWorking(p);
    await run(() => (action === 'link' ? linkProvider(p) : unlinkProvider(p)));
    setWorking(null);
  };
  const leave = () => void signOut().then(() => router.replace('/'));

  return (
    <AccountPage title="Cuenta y seguridad" testID="account-screen">
      <Card style={styles.card} testID="account-email">
        <AppText variant="label" tone="muted">
          Correo
        </AppText>
        <AppText variant="bodyStrong">{account.email ?? 'Sin correo'}</AppText>
        <View style={styles.row}>
          <Chip
            label={account.emailVerified ? 'Verificado' : 'Sin verificar'}
            tone={account.emailVerified ? 'lime' : 'accent'}
            size="sm"
            icon={account.emailVerified ? 'checkmark-circle' : 'alert-circle-outline'}
          />
        </View>
        {account.emailVerified ? null : (
          <Button
            label="Verificar correo"
            variant="soft"
            onPress={() => router.push('/auth/verify')}
            testID="verify-email"
          />
        )}
      </Card>

      <View style={styles.section}>
        <AppText variant="h2" accessibilityRole="header">
          Métodos de acceso
        </AppText>
        {account.methods.password ? (
          <Card style={styles.card} testID="method-password">
            <AppText variant="bodyStrong">Correo y contraseña</AppText>
            <Button
              label="Cambiar contraseña"
              variant="secondary"
              onPress={() => router.push('/account/password')}
              testID="change-password"
            />
          </Card>
        ) : null}
        {PROVIDERS.filter((p) => !!linked(p) || providers[p]).map((p) => {
          const identity = linked(p);
          return (
            <Card key={p} style={styles.card} testID={`method-${p}`}>
              <AppText variant="bodyStrong">{PROVIDER_NAME[p]}</AppText>
              <AppText variant="caption" tone="muted">
                {identity
                  ? `Vinculado${identity.emailHint ? ` (${identity.emailHint})` : ''}`
                  : 'No vinculado'}
              </AppText>
              <Button
                label={
                  identity ? `Desvincular ${PROVIDER_NAME[p]}` : `Vincular ${PROVIDER_NAME[p]}`
                }
                variant="secondary"
                loading={busy && working === p}
                disabled={busy && working !== p}
                onPress={() => void change(p, identity ? 'unlink' : 'link')}
                testID={`${identity ? 'unlink' : 'link'}-${p}`}
              />
            </Card>
          );
        })}
        <FieldErrorText message={error} testID="methods-error" />
      </View>

      <View style={styles.section}>
        <AppText variant="h2" accessibilityRole="header">
          Seguridad y privacidad
        </AppText>
        <Button
          label="Sesiones activas"
          variant="secondary"
          icon="shield-checkmark-outline"
          onPress={() => router.push('/account/sessions')}
          testID="open-sessions"
        />
        <Button
          label="Privacidad y consentimientos"
          variant="secondary"
          icon="eye-outline"
          onPress={() => router.push('/account/privacy')}
          testID="open-privacy"
        />
      </View>

      <View style={styles.section}>
        <AppText variant="h2" accessibilityRole="header">
          Sesión
        </AppText>
        <Button label="Cerrar sesión" variant="soft" onPress={leave} testID="sign-out" />
        <Button
          label="Eliminar mi cuenta"
          variant="ghost"
          icon="trash-outline"
          onPress={() => router.push('/account/delete')}
          testID="open-delete"
        />
      </View>
    </AccountPage>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm },
  row: { flexDirection: 'row', gap: spacing.sm },
  section: { gap: spacing.md },
});
