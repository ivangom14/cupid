import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, useWindowDimensions, View } from 'react-native';

import { AppText, Button } from '@/components';
import { brand } from '@/config/brand';
import { spacing } from '@/design';
import { errorCode, type AuthProvider, type ConsentKind, type LegalDocument } from '@/domain/auth';
import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';
import { DocumentChecks } from './DocumentChecks';
import { LandingHero } from './LandingHero';
import { mandatoryChecks, toAcceptances, toggled } from './documents';
import { useSubmit } from './useSubmit';

const PROVIDER_LABEL: Record<AuthProvider, string> = {
  apple: 'Continuar con Apple',
  google: 'Continuar con Google',
};

const PROVIDER_NAME: Record<AuthProvider, string> = { apple: 'Apple', google: 'Google' };

/** Aviso bajo los botones mientras algún proveedor no está activo en este entorno. */
function soonNotice(pending: AuthProvider[]): string {
  return `Muy pronto podrás entrar con ${pending.map((p) => PROVIDER_NAME[p]).join(' y ')}. De momento, usa tu correo.`;
}

const SIGN_OUT_NOTICE = {
  retrying:
    'Has cerrado sesión en este dispositivo, pero no hemos podido contactar con el servidor. Lo reintentaremos al recuperar la conexión.',
  unconfirmed:
    'Has cerrado sesión en este dispositivo, pero no hemos podido avisar al servidor. Al volver a entrar puedes revisar tus sesiones abiertas.',
};

/** Pantalla de acceso (`/auth`). */
export function LandingScreen() {
  const router = useRouter();
  const { providers, signInWithProvider, getLegalDocuments, signOutNotice } = useAuth();
  const { busy, error, setError, run } = useSubmit();
  const [pending, setPending] = useState<AuthProvider | null>(null);
  const [docs, setDocs] = useState<LegalDocument[]>([]);
  const [accepted, setAccepted] = useState<ReadonlySet<ConsentKind>>(new Set());
  const { width, height } = useWindowDimensions();

  const social = async (provider: AuthProvider, withDocs?: LegalDocument[]) => {
    const result = await run(() =>
      signInWithProvider(provider, withDocs ? toAcceptances(withDocs, accepted) : undefined),
    );
    if (result.ok) {
      router.replace('/');
    } else if (!withDocs && errorCode(result.error) === 'documents_required') {
      // Cuenta nueva: hay que aceptar condiciones y privacidad antes de crearla.
      const loaded = await run(async () => setDocs(mandatoryChecks(await getLegalDocuments())));
      if (loaded.ok) {
        setPending(provider);
        setError(null);
      }
    }
  };

  const mandatory = docs;
  const canConfirm = mandatory.length > 0 && mandatory.every((d) => accepted.has(d.kind));
  // Los botones se muestran siempre; los que aún no tienen credenciales quedan desactivados (nada
  // se simula: pulsar uno inactivo no hace nada).
  const unavailable = (['apple', 'google'] as const).filter((p) => !providers[p]);
  const soon = unavailable.length > 0 ? soonNotice(unavailable) : null;

  return (
    <AuthScreen
      title={brand.slogan}
      subtitle="Tus amistades y la comunidad te ayudan a encontrar pareja."
      error={error}
      primary={
        pending
          ? {
              label: 'Aceptar y continuar',
              onPress: () => void social(pending, docs),
              loading: busy,
              disabled: !canConfirm,
              testID: 'social-confirm',
            }
          : {
              label: 'Crear cuenta con correo',
              onPress: () => router.push('/auth/register'),
              testID: 'continue-email',
            }
      }
      secondary={
        pending
          ? [{ label: 'Cancelar', onPress: () => setPending(null), testID: 'social-cancel' }]
          : [
              {
                label: 'Ya tengo cuenta: iniciar sesión',
                onPress: () => router.push('/auth/login'),
                testID: 'have-account',
              },
            ]
      }
      testID="landing-screen"
    >
      {signOutNotice ? (
        <AppText variant="bodyStrong" accessibilityRole="alert" testID="signout-notice">
          {SIGN_OUT_NOTICE[signOutNotice]}
        </AppText>
      ) : null}
      {pending ? (
        <View style={styles.block}>
          <AppText variant="bodyStrong">Para crear tu cuenta necesitamos que aceptes:</AppText>
          <DocumentChecks
            documents={docs}
            accepted={accepted}
            onToggle={(kind, on) => setAccepted((s) => toggled(s, kind, on))}
            onRead={() => router.push('/auth/legal')}
          />
        </View>
      ) : (
        <>
          <LandingHero compact={height < 700} width={width} />
          <View style={styles.block}>
            {(['apple', 'google'] as const).map((p) => (
              <Button
                key={p}
                label={PROVIDER_LABEL[p]}
                variant="secondary"
                size="lg"
                loading={busy && providers[p]}
                disabled={!providers[p]}
                accessibilityHint={providers[p] ? undefined : (soon ?? undefined)}
                onPress={() => void social(p)}
                testID={`social-${p}`}
              />
            ))}
            {soon ? (
              <AppText
                variant="caption"
                tone="muted"
                style={styles.center}
                testID="social-coming-soon"
              >
                {soon}
              </AppText>
            ) : null}
          </View>
          <AppText variant="caption" tone="muted" testID="adult-notice">
            cupii es solo para mayores de {brand.minAge} años.
          </AppText>
          <Button
            label="Condiciones de uso y aviso de privacidad"
            variant="ghost"
            onPress={() => router.push('/auth/legal')}
            testID="legal-link"
          />
        </>
      )}
    </AuthScreen>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  center: { textAlign: 'center' },
});
