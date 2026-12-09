import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { ErrorState, FieldErrorText, LoadingState, PasswordField, TextField } from '@/components';
import { spacing } from '@/design';
import { emailMessage, normalizeEmail, passwordMessage, type ConsentKind } from '@/domain/auth';
import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';
import { DocumentChecks } from './DocumentChecks';
import { mandatoryChecks, optionalAtSignUp, toAcceptances, toggled } from './documents';
import { setPendingCredentials } from './pendingEmail';
import { useAsync } from './useAsync';
import { useSubmit } from './useSubmit';

const NEED_DOCS = 'Necesitas aceptar las condiciones de uso y el aviso de privacidad.';

/** Registro con correo y contraseña (`/auth/register`). */
export function RegisterScreen() {
  const router = useRouter();
  const { register, getLegalDocuments } = useAuth();
  const docs = useAsync(getLegalDocuments);
  const { busy, error, run } = useSubmit();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [accepted, setAccepted] = useState<ReadonlySet<ConsentKind>>(new Set());
  const [attempted, setAttempted] = useState(false);

  const all = docs.data ?? [];
  const mandatory = mandatoryChecks(all);
  const optional = optionalAtSignUp(all);
  const emailError = attempted ? emailMessage(email) : null;
  const passwordError = attempted ? passwordMessage(password) : null;
  const missingDocs = mandatory.length === 0 || !mandatory.every((d) => accepted.has(d.kind));

  const submit = async () => {
    setAttempted(true);
    if (emailMessage(email) || passwordMessage(password) || missingDocs) return;
    const clean = normalizeEmail(email);
    const result = await run(() =>
      register({ email: clean, password, acceptedDocuments: toAcceptances(all, accepted) }),
    );
    if (result.ok) {
      setPendingCredentials(clean, password);
      router.replace('/auth/verify');
    }
  };

  return (
    <AuthScreen
      title="Crea tu cuenta"
      subtitle="Solo necesitas un correo y una contraseña."
      error={error}
      primary={{
        label: 'Crear cuenta',
        onPress: () => void submit(),
        loading: busy,
        disabled: docs.loading || !!docs.error,
        testID: 'register-submit',
      }}
      secondary={[
        {
          label: 'Ya tengo cuenta',
          onPress: () => router.replace('/auth/login'),
          testID: 'to-login',
        },
      ]}
      testID="register-screen"
    >
      <View style={styles.form}>
        <TextField
          label="Correo electrónico"
          value={email}
          onChangeText={setEmail}
          error={emailError}
          keyboardType="email-address"
          autoCapitalize="none"
          autoComplete="email"
          testID="register-email"
        />
        <PasswordField
          label="Contraseña"
          purpose="new"
          value={password}
          onChangeText={setPassword}
          error={passwordError}
          helper="Entre 10 y 128 caracteres. Mejor una frase larga que algo corto y raro."
          testID="register-password"
        />
        {docs.loading ? (
          <LoadingState label="Cargando documentos…" />
        ) : docs.error ? (
          <ErrorState message={docs.error} onRetry={() => void docs.reload()} />
        ) : (
          <>
            <DocumentChecks
              documents={mandatory}
              accepted={accepted}
              onToggle={(kind, on) => setAccepted((s) => toggled(s, kind, on))}
              onRead={() => router.push('/auth/legal')}
            />
            <FieldErrorText
              message={attempted && missingDocs ? NEED_DOCS : null}
              testID="docs-error"
            />
            <DocumentChecks
              caption="Opcional"
              documents={optional}
              accepted={accepted}
              onToggle={(kind, on) => setAccepted((s) => toggled(s, kind, on))}
            />
          </>
        )}
      </View>
    </AuthScreen>
  );
}

const styles = StyleSheet.create({ form: { gap: spacing.lg } });
