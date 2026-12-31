import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, useWindowDimensions, View } from 'react-native';

import { AppText, Button } from '@/components';
import { SOCIAL_SIGN_IN_VISIBLE } from '@/config/authMethods';
import { brand } from '@/config/brand';
import type { AuthProviders } from '@/contracts/api.generated';
import { colors, spacing } from '@/design';
import { errorCode, type AuthProvider, type ConsentKind, type LegalDocument } from '@/domain/auth';
import { useAuth } from '@/session/authContext';

import { AuthScreen } from './AuthScreen';
import { DocumentChecks } from './DocumentChecks';
import { HERO_MAX_HEIGHT, HERO_MIN_HEIGHT, LandingHero } from './LandingHero';
import { mandatoryChecks, toAcceptances, toggled } from './documents';
import { useSubmit } from './useSubmit';

const PROVIDER_LABEL: Record<AuthProvider, string> = {
  apple: 'Continuar con Apple',
  google: 'Continuar con Google',
};

const joined = (items: string[], last: string) =>
  items.length > 1 ? `${items.slice(0, -1).join(', ')} ${last} ${items.at(-1)}` : items.join('');

/** Aviso bajo los botones mientras algún método no está activo en este entorno. */
function soonNotice(providers: AuthProviders): string | null {
  const off = [
    SOCIAL_SIGN_IN_VISIBLE && !providers.apple ? 'Apple' : null,
    SOCIAL_SIGN_IN_VISIBLE && !providers.google ? 'Google' : null,
    providers.phone ? null : 'teléfono',
    providers.emailPassword ? null : 'correo',
  ].filter((name): name is string => name !== null);
  if (off.length === 0) return null;
  const on = [
    providers.emailPassword ? 'tu correo' : null,
    providers.phone ? 'tu teléfono' : null,
  ].filter((name): name is string => name !== null);
  const meanwhile = on.length > 0 ? ` De momento, usa ${joined(on, 'o')}.` : '';
  return `Muy pronto podrás entrar con ${joined(off, 'y')}.${meanwhile}`;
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
  const { width } = useWindowDimensions();
  // Hueco libre que deja el resto de la pantalla: la escena se ajusta a él (sin scroll) y, si no
  // cabe ni a su tamaño mínimo, se omite.
  const [free, setFree] = useState(0);
  const [rest, setRest] = useState(0);
  const heroHeight = Math.min(HERO_MAX_HEIGHT, free - rest - spacing.lg);
  const showHero = heroHeight >= HERO_MIN_HEIGHT;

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
  const soon = soonNotice(providers);
  const hintFor = (on: boolean | undefined) => (on ? undefined : (soon ?? undefined));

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
              label: 'Continuar con correo',
              onPress: () => router.push('/auth/register'),
              disabled: !providers.emailPassword,
              testID: 'continue-email',
            }
      }
      beforePrimary={
        pending ? null : (
          <>
            <Button
              label="Continuar con teléfono"
              variant="secondary"
              size="lg"
              disabled={!providers.phone}
              accessibilityHint={hintFor(providers.phone)}
              onPress={() => router.push('/auth/phone')}
              testID="continue-phone"
            />
            <View style={styles.divider} testID="or-divider">
              <View style={styles.line} />
              <AppText variant="caption" tone="muted">
                o
              </AppText>
              <View style={styles.line} />
            </View>
          </>
        )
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
          {/* Todo el hueco libre entre la cabecera y el pie: la escena ocupa lo que dejan el aviso
              legal y los separadores (de 176 a 300 px) y, si no cabe, se omite y el aviso queda
              centrado. Se miden el hueco y el aviso, nunca la propia escena: no hay oscilación. */}
          <View
            style={styles.free}
            testID="hero-slot"
            onLayout={(e) => setFree(Math.floor(e.nativeEvent.layout.height))}
          >
            {showHero ? <LandingHero height={heroHeight} width={width} /> : null}
            <View
              style={styles.rest}
              onLayout={(e) => setRest(Math.ceil(e.nativeEvent.layout.height))}
            >
              {SOCIAL_SIGN_IN_VISIBLE ? (
                <View style={styles.block}>
                  {(['apple', 'google'] as const).map((p) => (
                    <Button
                      key={p}
                      label={PROVIDER_LABEL[p]}
                      variant="secondary"
                      size="lg"
                      loading={busy && providers[p]}
                      disabled={!providers[p]}
                      accessibilityHint={hintFor(providers[p])}
                      onPress={() => void social(p)}
                      testID={`social-${p}`}
                    />
                  ))}
                </View>
              ) : null}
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
              <View style={styles.legal}>
                <AppText variant="caption" tone="muted" testID="adult-notice">
                  cupii es solo para mayores de {brand.minAge} años.
                </AppText>
                <Button
                  label="Condiciones de uso y aviso de privacidad"
                  variant="ghost"
                  onPress={() => router.push('/auth/legal')}
                  testID="legal-link"
                />
              </View>
            </View>
          </View>
        </>
      )}
    </AuthScreen>
  );
}

const styles = StyleSheet.create({
  block: { gap: spacing.md },
  divider: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  line: { flex: 1, height: StyleSheet.hairlineWidth, backgroundColor: colors.border },
  center: { textAlign: 'center' },
  // Ocupa el espacio libre del área de contenido (que ya llena la pantalla) para medirlo.
  free: { flex: 1, justifyContent: 'center', gap: spacing.lg },
  rest: { gap: spacing.lg },
  legal: { alignItems: 'center' },
});
