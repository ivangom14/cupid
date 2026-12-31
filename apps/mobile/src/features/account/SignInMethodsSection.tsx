import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, Chip, FieldErrorText, PasswordField, Sheet } from '@/components';
import { SOCIAL_SIGN_IN_VISIBLE } from '@/config/authMethods';
import { spacing } from '@/design';
import { errorCode, type Account, type AuthProvider } from '@/domain/auth';
import { useSubmit } from '@/features/auth/useSubmit';
import { useAuth } from '@/session/authContext';

const PROVIDERS: AuthProvider[] = ['apple', 'google'];
const PROVIDER_NAME: Record<AuthProvider, string> = { apple: 'Apple', google: 'Google' };

export const ONLY_METHOD_NOTICE = 'Es tu único método de acceso. Añade otro antes de quitarlo.';
const WRONG_PASSWORD = 'La contraseña no es correcta.';

type Removal = 'phone' | 'password' | AuthProvider;

const REMOVAL_TITLE: Record<Removal, string> = {
  phone: 'Quitar número',
  password: 'Quitar contraseña',
  apple: 'Desvincular Apple',
  google: 'Desvincular Google',
};

const REMOVAL_TEXT: Record<Removal, string> = {
  phone: 'Dejarás de poder entrar en cupii con este número.',
  password: 'Dejarás de poder entrar con tu correo y contraseña. Escribe tu contraseña actual.',
  apple: 'Dejarás de poder entrar en cupii con Apple.',
  google: 'Dejarás de poder entrar en cupii con Google.',
};

/**
 * Métodos que cuentan para entrar (mismo criterio que el servidor): la contraseña solo si el correo
 * está verificado.
 */
function methodCount(account: Account) {
  const email = account.methods.password && account.emailVerified && !!account.email ? 1 : 0;
  const total = email + account.methods.identities.length + (account.methods.phone ? 1 : 0);
  return { email, total };
}

function OnlyMethod({ testID }: { testID: string }) {
  return (
    <AppText variant="caption" tone="muted" testID={testID}>
      {ONLY_METHOD_NOTICE}
    </AppText>
  );
}

/** «Métodos de acceso» de `/account`: una fila por método, con confirmación para quitar. */
export function SignInMethodsSection({ account }: { account: Account }) {
  const router = useRouter();
  const { providers, linkProvider, unlinkProvider, unlinkPhone, removePassword } = useAuth();
  const link = useSubmit();
  const removal = useSubmit();
  const [working, setWorking] = useState<AuthProvider | null>(null);
  const [removing, setRemoving] = useState<Removal | null>(null);
  const [password, setPassword] = useState('');
  const [attempted, setAttempted] = useState(false);

  const count = methodCount(account);
  const canRemove = count.total > 1;
  const canRemovePassword = account.methods.password && count.total - count.email >= 1;
  const phone = account.methods.phone;

  const open = (what: Removal) => {
    setPassword('');
    setAttempted(false);
    link.setError(null);
    removal.setError(null);
    setRemoving(what);
  };
  const close = () => setRemoving(null);

  const confirm = async () => {
    if (!removing) return;
    setAttempted(true);
    if (removing === 'password' && !password) return;
    const result = await removal.run(() =>
      removing === 'phone'
        ? unlinkPhone()
        : removing === 'password'
          ? removePassword(password)
          : unlinkProvider(removing),
    );
    if (result.ok) close();
    else if (errorCode(result.error) === 'invalid_credentials') removal.setError(WRONG_PASSWORD);
  };

  const connect = async (p: AuthProvider) => {
    setWorking(p);
    await link.run(() => linkProvider(p));
    setWorking(null);
  };

  return (
    <View style={styles.section}>
      <AppText variant="h2" accessibilityRole="header">
        Métodos de acceso
      </AppText>

      <Card style={styles.card} testID="method-password">
        <AppText variant="bodyStrong">Correo y contraseña</AppText>
        <AppText variant="caption" tone="muted">
          {account.email ?? 'Sin correo'}
          {account.email && !account.methods.password ? ' · Sin contraseña' : ''}
        </AppText>
        {account.email ? (
          <View style={styles.row}>
            <Chip
              label={account.emailVerified ? 'Verificado' : 'Sin verificar'}
              tone={account.emailVerified ? 'lime' : 'accent'}
              size="sm"
              icon={account.emailVerified ? 'checkmark-circle' : 'alert-circle-outline'}
            />
          </View>
        ) : null}
        {!account.email ? (
          <Button
            label="Añadir correo"
            variant="secondary"
            onPress={() => router.push('/account/email')}
            testID="add-email-method"
          />
        ) : account.emailVerified ? null : (
          <>
            <Button
              label="Verificar correo"
              variant="soft"
              onPress={() => router.push('/auth/verify')}
              testID="verify-email"
            />
            <Button
              label="Añadir otro correo"
              variant="ghost"
              onPress={() => router.push('/account/email')}
              testID="add-email-method"
            />
          </>
        )}
        {account.email && account.emailVerified && !account.methods.password ? (
          <Button
            label="Crear contraseña"
            variant="secondary"
            onPress={() => router.push('/account/create-password')}
            testID="create-password"
          />
        ) : null}
        {account.methods.password ? (
          <>
            <Button
              label="Cambiar contraseña"
              variant="secondary"
              onPress={() => router.push('/account/password')}
              testID="change-password"
            />
            {canRemovePassword ? (
              <Button
                label="Quitar contraseña"
                variant="ghost"
                onPress={() => open('password')}
                testID="remove-password"
              />
            ) : (
              <OnlyMethod testID="only-method-password" />
            )}
          </>
        ) : null}
      </Card>

      <Card style={styles.card} testID="method-phone">
        <AppText variant="bodyStrong">Teléfono</AppText>
        <AppText variant="caption" tone="muted" testID="phone-status">
          {phone
            ? `Vinculado (${phone.hint})`
            : providers.phone
              ? 'No vinculado'
              : 'No vinculado · Aún no disponible'}
        </AppText>
        <Button
          label={phone ? 'Cambiar número' : 'Añadir número'}
          variant="secondary"
          disabled={!providers.phone}
          onPress={() => router.push('/account/phone')}
          testID="edit-phone"
        />
        {phone ? (
          canRemove ? (
            <Button
              label="Quitar número"
              variant="ghost"
              onPress={() => open('phone')}
              testID="remove-phone"
            />
          ) : (
            <OnlyMethod testID="only-method-phone" />
          )
        ) : null}
      </Card>

      {PROVIDERS.filter(
        // Apple/Google ocultos por ahora (config/authMethods): solo se ve una identidad ya vinculada.
        (p) => SOCIAL_SIGN_IN_VISIBLE || account.methods.identities.some((i) => i.provider === p),
      ).map((p) => {
        const identity = account.methods.identities.find((i) => i.provider === p);
        const name = PROVIDER_NAME[p];
        return (
          <Card key={p} style={styles.card} testID={`method-${p}`}>
            <AppText variant="bodyStrong">{name}</AppText>
            <AppText variant="caption" tone="muted">
              {identity
                ? `Vinculado${identity.emailHint ? ` (${identity.emailHint})` : ''}`
                : providers[p]
                  ? 'No vinculado'
                  : 'No vinculado · Aún no disponible'}
            </AppText>
            {!identity ? (
              <Button
                label={`Vincular ${name}`}
                variant="secondary"
                loading={link.busy && working === p}
                disabled={!providers[p] || (link.busy && working !== p)}
                onPress={() => void connect(p)}
                testID={`link-${p}`}
              />
            ) : canRemove ? (
              <Button
                label={`Desvincular ${name}`}
                variant="secondary"
                onPress={() => open(p)}
                testID={`unlink-${p}`}
              />
            ) : (
              <OnlyMethod testID={`only-method-${p}`} />
            )}
          </Card>
        );
      })}
      <FieldErrorText message={link.error} testID="methods-error" />

      <Sheet
        visible={removing !== null}
        title={removing ? REMOVAL_TITLE[removing] : ''}
        onClose={close}
        testID="remove-sheet"
        footer={
          <>
            <FieldErrorText message={removal.error} testID="remove-error" />
            <Button
              label={removing ? REMOVAL_TITLE[removing] : ''}
              variant="danger"
              loading={removal.busy}
              onPress={() => void confirm()}
              testID="remove-confirm"
            />
            <Button label="Cancelar" variant="ghost" onPress={close} testID="remove-cancel" />
          </>
        }
      >
        <AppText variant="body">{removing ? REMOVAL_TEXT[removing] : ''}</AppText>
        {removing === 'password' ? (
          <PasswordField
            label="Contraseña actual"
            purpose="current"
            value={password}
            onChangeText={setPassword}
            error={attempted && !password ? 'Escribe tu contraseña actual.' : null}
            testID="remove-password-input"
          />
        ) : null}
      </Sheet>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm },
  row: { flexDirection: 'row', gap: spacing.sm },
  section: { gap: spacing.md },
});
