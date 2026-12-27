import { useRouter } from 'expo-router';
import { useQueryClient } from '@tanstack/react-query';
import { useContext, useState } from 'react';
import { Alert, Platform, Pressable, StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  Card,
  Chip,
  ErrorState,
  Icon,
  ProfilePhoto,
  Screen,
  ScreenHeader,
  FlechazoMark,
  StatTile,
  ToggleRow,
} from '@/components';
import { colors, MIN_TOUCH, radii, spacing, strokes } from '@/design';
import {
  computeCompleteness,
  declaredAge,
  PROFILE_LIMITS,
  roleFlags,
  toggleRole,
  type MyProfile,
  type Role,
} from '@/domain';
import { useRepositories } from '@/data/DataSourceProvider';
import { AuthContext } from '@/session/authContext';
import { errorMessage as authErrorMessage } from '@/domain/auth';
import { ConsentRequiredError, type EligibilityBlocker } from '@/domain/profile';
import { ConsentCard, useSensitiveConsent } from '@/features/profile-editor/consent';
import { MY_PROFILE_KEY, useIsServerSource } from '@/features/profile-editor/hooks';
import { useSession } from '@/session/SessionProvider';

import { ConnectionsSummary } from '@/features/connections/ConnectionsSummary';
import { ImpactCard } from '@/features/connections/ImpactCard';
import { ReputationCard } from '@/features/reputation/ReputationCard';
import { CupidActivityCard } from '@/features/cupid/CupidActivityCard';
import { useRecommendations } from '@/features/recommendations/hooks';
import { photosAsProfile } from '@/features/profile-photos';

import { useMyProfileQuery, useProfileDraftQuery } from './hooks';
import { REQUIREMENT_INFO, type EditSection } from './requirements';

const AVATAR = 80;

/** Qué falta para ser visible, en español natural (a partir de los `blockers` del servidor). */
const BLOCKER_LABEL: Record<EligibilityBlocker, string> = {
  seeking_off: 'activar «Busco pareja»',
  profile_incomplete: 'completar tu perfil',
  consent_missing: 'dar tu consentimiento para datos sensibles',
  account_inactive: 'que tu cuenta esté activa',
  age_unconfirmed: 'confirmar tu edad',
};

export const ELIGIBLE_LABEL = 'Visible para buscar pareja';

export function ProfileScreen() {
  const router = useRouter();
  const mine = useMyProfileQuery();
  const draft = useProfileDraftQuery();
  const { roles, setRoles, activity, resetDemo } = useSession();
  const server = useIsServerSource();
  const hasNotifications = useRepositories().notifications !== undefined;
  const queryClient = useQueryClient();
  const consent = useSensitiveConsent();
  const [consentOpen, setConsentOpen] = useState(false);
  const [rolesFailure, setRolesFailure] = useState<string | null>(null);
  // Opcional a propósito: sin proveedor de autenticación (pruebas aisladas) se comporta como demo.
  const auth = useContext(AuthContext);
  const isDemo = !auth || auth.status === 'demo';
  const recs = useRecommendations();
  const [confirming, setConfirming] = useState(false);
  const accepted = recs.data?.filter((r) => r.status === 'accepted').length ?? 0;

  const isCupid = roles.includes('cupid');
  const isCandidate = roles.includes('candidate');
  const onlyOne = roles.length === 1;
  const profile = mine.data ?? null;
  const today = new Date();
  // Cuentas: la completitud y la elegibilidad las calcula el servidor (el cliente no las decide).
  const completeness = profile
    ? (profile.completeness ?? computeCompleteness(profile, roleFlags(roles), today))
    : null;
  const eligibility = server ? profile?.eligibility : undefined;
  const seekingIncomplete = isCandidate && !completeness?.seekingReady;
  const edit = (section: EditSection) => router.push(`/profile/edit/${section}`);
  const firstMissing = completeness?.missingRequired[0];
  const completeProfile = () =>
    !profile
      ? router.push('/profile/setup')
      : edit(firstMissing ? REQUIREMENT_INFO[firstMissing].section : 'basics');

  const toggle = (role: Role) => (enabled: boolean) => {
    const next = toggleRole(roles, role, enabled);
    if (!next) return;
    setRolesFailure(null);
    // «Busco pareja» exige el consentimiento de datos sensibles: sin él no se activa el rol.
    if (role === 'candidate' && enabled && consent.required && !consent.granted) {
      setConsentOpen(true);
      return;
    }
    setRoles(next)
      .then(() => {
        if (server) void queryClient.invalidateQueries({ queryKey: MY_PROFILE_KEY });
      })
      .catch((error: unknown) => {
        if (error instanceof ConsentRequiredError) setConsentOpen(true);
        else setRolesFailure(authErrorMessage(error));
      });
  };

  const doReset = async () => {
    setConfirming(false);
    await resetDemo();
    router.replace('/welcome');
  };

  const askReset = () => {
    if (Platform.OS === 'web') {
      setConfirming(true);
      return;
    }
    Alert.alert(
      isDemo ? '¿Reiniciar la demo?' : '¿Borrar los datos de prueba?',
      'Se borrarán tu actividad, tus modos, tu perfil de prueba, su borrador y tus fotos de esta demo.',
      [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Reiniciar', style: 'destructive', onPress: () => void doReset() },
      ],
    );
  };

  return (
    <Screen header={<ScreenHeader title="Perfil" />}>
      {mine.isPending ? (
        <View
          style={styles.skeleton}
          accessibilityRole="progressbar"
          accessibilityLabel="Cargando perfil…"
        />
      ) : mine.isError ? (
        <ErrorState onRetry={() => void mine.refetch()} />
      ) : profile ? (
        <ProfileHeader
          profile={profile}
          age={declaredAge(profile.basics.birthDate, today)}
          server={server}
          onPreview={() => router.push('/profile/preview')}
          onEdit={() => edit('basics')}
        />
      ) : (
        <Card style={styles.cta} testID="profile-cta">
          <AppText variant="h2" accessibilityRole="header">
            {server ? 'Tu perfil' : 'Tu perfil de prueba'}
          </AppText>
          <AppText variant="body" tone="muted">
            {server
              ? 'Créalo para elegir cómo te ven otras personas. Se guarda en tu cuenta.'
              : 'Créalo para elegir cómo te ven otras personas. Se guarda solo en este dispositivo.'}
          </AppText>
          <Button
            label={draft.data ? 'Continuar mi perfil' : 'Crea tu perfil'}
            icon="person-outline"
            onPress={() => router.push('/profile/setup')}
            testID="profile-cta-button"
          />
        </Card>
      )}

      {eligibility && isCandidate ? (
        <Card style={styles.warning} testID="eligibility" accessibilityLiveRegion="polite">
          <AppText variant="bodyStrong" testID="eligibility-status">
            {eligibility.visible
              ? ELIGIBLE_LABEL
              : `Todavía no apareces ante otras personas. Te falta: ${eligibility.blockers
                  .map((b) => BLOCKER_LABEL[b])
                  .join('; ')}.`}
          </AppText>
        </Card>
      ) : null}

      {profile && completeness && isCandidate ? (
        <View style={styles.section} testID="completeness-section">
          <View style={styles.divider} />
          <AppText variant="h2" accessibilityRole="header">
            {completeness.percent >= 100 ? 'Tu perfil está completo' : 'Completa tu perfil'}
          </AppText>
          <View
            style={styles.track}
            accessibilityRole="progressbar"
            accessibilityLabel={`Perfil completo al ${completeness.percent} %`}
            accessibilityValue={{ min: 0, max: 100, now: completeness.percent }}
          >
            <View style={[styles.fill, { width: `${completeness.percent}%` }]} />
          </View>
          <AppText variant="bodyStrong" testID="completeness-percent">
            {completeness.percent} %
          </AppText>
          {completeness.seekingReady ? (
            <AppText variant="body" tone="muted" testID="completeness-ready">
              Ya puedes aparecer en propuestas de la comunidad
            </AppText>
          ) : null}
          {[...completeness.missingRequired, ...completeness.missingRecommended].length > 0 ? (
            <View style={styles.list}>
              <AppText variant="caption" tone="muted">
                {completeness.seekingReady ? 'Para mejorarlo' : 'Te falta'}
              </AppText>
              {completeness.missingRequired.map((id) => (
                <MissingRow key={id} id={id} required onPress={edit} />
              ))}
              {completeness.missingRecommended.map((id) => (
                <MissingRow key={id} id={id} onPress={edit} />
              ))}
            </View>
          ) : null}
        </View>
      ) : null}

      {profile ? <MyProfileSection profile={profile} seeking={isCandidate} onEdit={edit} /> : null}

      <View style={styles.section} testID="activity-section">
        <View style={styles.divider} />
        <AppText variant="h2" accessibilityRole="header">
          Mi actividad como Cupido
        </AppText>
        {isCupid && server ? (
          <>
            <CupidActivityCard />
            <ImpactCard />
            <ReputationCard />
          </>
        ) : isCupid ? (
          <>
            <View style={styles.row}>
              <StatTile
                icon="people-outline"
                value={activity.evaluated}
                label="Parejas evaluadas"
              />
              <StatTile
                leading={<FlechazoMark size={spacing.xl} />}
                value={activity.fit}
                label="Flechazos enviados"
              />
            </View>
            <AppText variant="caption" tone="muted">
              En este dispositivo
            </AppText>
          </>
        ) : (
          <AppText variant="body" tone="muted">
            Activa Cupido en Mis modos para evaluar parejas y ver tu actividad.
          </AppText>
        )}
      </View>

      <View style={styles.section} testID="connections-section">
        <View style={styles.divider} />
        <View style={styles.titleRow}>
          <AppText variant="h2" accessibilityRole="header">
            Mis conexiones
          </AppText>
          {server ? null : <Chip label="Demo" tone="outline" size="sm" />}
        </View>
        {server ? (
          <ConnectionsSummary />
        ) : isCandidate ? (
          <View style={styles.row}>
            <StatTile
              icon="people-outline"
              value={recs.data ? recs.data.length : '–'}
              label="Recomendaciones recibidas"
            />
            <StatTile
              icon="heart-outline"
              value={recs.data ? accepted : '–'}
              label="Propuestas que me interesan"
            />
          </View>
        ) : (
          <AppText variant="body" tone="muted">
            Activa Busco pareja para recibir propuestas de la comunidad
          </AppText>
        )}
      </View>

      <View style={styles.section}>
        <View style={styles.divider} />
        <AppText variant="h2" accessibilityRole="header">
          Mis modos
        </AppText>
        <ToggleRow
          icon="sparkles"
          title="Cupido"
          description="Evalúa parejas y ayuda a otros"
          value={isCupid}
          disabled={onlyOne && isCupid}
          onValueChange={toggle('cupid')}
          testID="toggle-cupid"
        />
        <ToggleRow
          icon="people"
          title="Busco pareja"
          description="Recibe propuestas de la comunidad"
          value={isCandidate}
          disabled={onlyOne && isCandidate}
          onValueChange={toggle('candidate')}
          testID="toggle-candidate"
        />
        {consentOpen ? (
          <ConsentCard
            onGrant={consent.grant}
            onGranted={() => {
              setConsentOpen(false);
              const next = toggleRole(roles, 'candidate', true);
              if (next) {
                setRoles(next)
                  .then(() => queryClient.invalidateQueries({ queryKey: MY_PROFILE_KEY }))
                  .catch((error: unknown) => setRolesFailure(authErrorMessage(error)));
              }
            }}
            onDismiss={() => setConsentOpen(false)}
          />
        ) : null}
        {rolesFailure ? (
          <AppText variant="caption" tone="accent" accessibilityRole="alert" testID="roles-error">
            {rolesFailure}
          </AppText>
        ) : null}
        {seekingIncomplete && !server ? (
          <Card style={styles.warning} testID="seeking-incomplete" accessibilityLiveRegion="polite">
            <AppText variant="body">
              No aparecerás ante otras personas hasta completar tu perfil.
            </AppText>
            <Button
              label="Completar perfil"
              variant="accent"
              onPress={completeProfile}
              testID="seeking-incomplete-cta"
            />
          </Card>
        ) : null}
        {onlyOne ? (
          <AppText variant="caption" tone="muted" accessibilityLiveRegion="polite">
            Necesitas al menos un modo activo.
          </AppText>
        ) : null}
        <AppText variant="caption" tone="muted">
          Puedes participar solo como Cupido sin aparecer como candidato: si desactivas Busco
          pareja, dejas de recibir propuestas y de aparecer ante otros; tus datos se conservan.
        </AppText>
      </View>

      <View style={styles.section}>
        <View style={styles.divider} />
        <AppText variant="h2" accessibilityRole="header">
          Configuración
        </AppText>
        {server ? null : (
          <AppText variant="caption" tone="muted">
            Los perfiles, recomendaciones y cifras de conexiones son datos de demostración
            ficticios. Tu actividad se guarda solo en este dispositivo.
          </AppText>
        )}
        <AppText variant="caption" tone="muted" testID="privacy-note">
          Privado: tu fecha de nacimiento exacta, tu género y tus preferencias de búsqueda nunca se
          muestran a otras personas; solo se ven tu edad declarada y tu ciudad.
        </AppText>
        {hasNotifications ? (
          <Button
            label="Notificaciones"
            variant="secondary"
            icon="notifications-outline"
            onPress={() => router.push('/notifications/settings')}
            testID="open-notification-settings"
          />
        ) : null}
        <Button
          label="Centro de seguridad"
          variant="secondary"
          icon="shield-checkmark-outline"
          onPress={() => router.push('/safety')}
          testID="open-safety"
        />
        {auth && auth.status === 'signedIn' ? (
          <>
            <Button
              label="Cuenta y seguridad"
              variant="secondary"
              icon="shield-checkmark-outline"
              onPress={() => router.push('/account')}
              testID="open-account"
            />
            <Button
              label="Cerrar sesión"
              variant="soft"
              onPress={() => void auth.signOut().then(() => router.replace('/'))}
              testID="profile-sign-out"
            />
          </>
        ) : null}
        {auth && auth.status === 'demo' ? (
          <Button
            label="Salir de la demo"
            variant="soft"
            onPress={() => void auth.leaveDemo().then(() => router.replace('/'))}
            testID="profile-leave-demo"
          />
        ) : null}
        {server ? null : confirming ? (
          <Card style={styles.confirm} testID="reset-confirm">
            <AppText variant="title" accessibilityRole="alert">
              {isDemo ? '¿Reiniciar la demo?' : '¿Borrar los datos de prueba?'}
            </AppText>
            <AppText variant="body" tone="muted">
              Se borrarán tu actividad, tus modos, tu perfil de prueba, su borrador y tus fotos de
              esta demo.
            </AppText>
            <View style={styles.row}>
              <Button
                label="Cancelar"
                variant="secondary"
                onPress={() => setConfirming(false)}
                style={styles.flex}
              />
              <Button
                label="Sí, reiniciar"
                variant="primary"
                onPress={() => void doReset()}
                style={styles.flex}
              />
            </View>
          </Card>
        ) : (
          <Button
            label={isDemo ? 'Reiniciar demo' : 'Borrar datos de prueba de este dispositivo'}
            variant="secondary"
            icon="refresh"
            onPress={askReset}
            testID="reset-data"
          />
        )}
      </View>
    </Screen>
  );
}

function ProfileHeader({
  profile,
  age,
  server,
  onPreview,
  onEdit,
}: {
  profile: MyProfile;
  server: boolean;
  age: number;
  onPreview: () => void;
  onEdit: () => void;
}) {
  const name = profile.basics.firstName;
  const avatar = photosAsProfile(profile.photos.slice(0, 1), name);
  return (
    <View style={styles.header} testID="profile-header">
      <View style={styles.headerTop}>
        <View style={styles.avatar}>
          <ProfilePhoto
            profile={avatar}
            crop="head"
            radius={radii.pill}
            style={StyleSheet.absoluteFill}
            testID="profile-avatar"
          />
        </View>
        <View style={styles.headerText}>
          <AppText variant="h1" tone="onNight" accessibilityRole="header">
            {name}, {age}
          </AppText>
          {profile.basics.city ? (
            <AppText variant="bodyStrong" tone="onNight" style={styles.city}>
              {profile.basics.city}
            </AppText>
          ) : null}
          {server ? null : (
            <View style={styles.tags}>
              <Chip label="Perfil de prueba" tone="accent" size="sm" />
            </View>
          )}
        </View>
      </View>
      <View style={styles.row}>
        <Button
          label="Ver como me ven"
          variant="secondary"
          icon="eye-outline"
          onPress={onPreview}
          style={styles.flex}
          testID="profile-preview"
        />
        <Button label="Editar" variant="accent" onPress={onEdit} testID="profile-edit" />
      </View>
    </View>
  );
}

function MissingRow({
  id,
  required,
  onPress,
}: {
  id: keyof typeof REQUIREMENT_INFO;
  required?: boolean;
  onPress: (section: EditSection) => void;
}) {
  const info = REQUIREMENT_INFO[id];
  return (
    <Pressable
      accessibilityRole="link"
      accessibilityLabel={`${info.label}${required ? '' : ' (recomendado)'}`}
      accessibilityHint="Abre la sección para completarlo"
      onPress={() => onPress(info.section)}
      style={styles.missing}
      testID={`completeness-item-${id}`}
    >
      <View style={styles.flex}>
        <AppText variant="body">{info.label}</AppText>
        {required ? null : (
          <AppText variant="caption" tone="muted">
            Recomendado
          </AppText>
        )}
      </View>
      <Icon name="chevron-forward" size={18} color={colors.inkMuted} />
    </Pressable>
  );
}

function summaries(profile: MyProfile): Record<EditSection, string> {
  const { basics, about, preferences } = profile;
  return {
    basics: [basics.firstName, basics.city].filter(Boolean).join(' · '),
    photos: `${profile.photos.length} de ${PROFILE_LIMITS.photosMax}`,
    about: about.interests.length
      ? `${about.interests.length} ${about.interests.length === 1 ? 'interés' : 'intereses'}`
      : about.bio
        ? 'Descripción añadida'
        : 'Sin completar',
    preferences: preferences
      ? `${preferences.ageMin}–${preferences.ageMax} años · hasta ${preferences.maxDistanceKm} km`
      : 'Sin completar',
    prompts: `${profile.prompts.length} de ${PROFILE_LIMITS.promptsMax}`,
  };
}

const SECTION_TITLES: Record<EditSection, string> = {
  basics: 'Información básica',
  photos: 'Fotos',
  about: 'Sobre ti',
  preferences: 'Preferencias',
  prompts: 'Preguntas',
};

function MyProfileSection({
  profile,
  seeking,
  onEdit,
}: {
  profile: MyProfile;
  seeking: boolean;
  onEdit: (section: EditSection) => void;
}) {
  const sums = summaries(profile);
  const sections: EditSection[] = seeking
    ? ['basics', 'photos', 'about', 'preferences', 'prompts']
    : ['basics'];
  return (
    <View style={styles.section} testID="my-profile-section">
      <View style={styles.divider} />
      <AppText variant="h2" accessibilityRole="header">
        Mi perfil
      </AppText>
      {sections.map((section) => (
        <Pressable
          key={section}
          accessibilityRole="button"
          accessibilityLabel={`Editar ${SECTION_TITLES[section]}`}
          accessibilityHint={sums[section]}
          onPress={() => onEdit(section)}
          style={styles.profileRow}
          testID={`profile-row-${section}`}
        >
          <View style={styles.flex}>
            <View style={styles.titleRow}>
              <AppText variant="bodyStrong">{SECTION_TITLES[section]}</AppText>
              {section === 'preferences' ? (
                <Chip label="Privado" icon="shield-checkmark-outline" tone="outline" size="sm" />
              ) : null}
            </View>
            <AppText variant="caption" tone="muted">
              {sums[section]}
            </AppText>
          </View>
          <AppText variant="label" tone="primary">
            Editar
          </AppText>
        </Pressable>
      ))}
      {seeking ? null : (
        <AppText variant="caption" tone="muted" testID="cupid-only-note">
          Para ayudar como Cupido no necesitas perfil sentimental
        </AppText>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  skeleton: { height: 200, borderRadius: radii.lg, backgroundColor: colors.border },
  // Verbena: cabecera «Tú» en bloque noche, avatar con anillo mandarina.
  header: {
    gap: spacing.lg,
    padding: spacing.lg,
    borderRadius: radii.xl,
    backgroundColor: colors.night,
  },
  headerTop: { flexDirection: 'row', alignItems: 'center', gap: spacing.lg },
  headerText: { flex: 1, gap: spacing.xs },
  city: { opacity: 0.8 },
  avatar: {
    width: AVATAR,
    height: AVATAR,
    borderRadius: radii.pill,
    overflow: 'hidden',
    borderWidth: strokes.bold + 1,
    borderColor: colors.primary,
  },
  tags: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  section: { gap: spacing.md },
  divider: { height: 1, backgroundColor: colors.border },
  titleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  row: { flexDirection: 'row', gap: spacing.sm },
  confirm: { gap: spacing.md },
  cta: { gap: spacing.md },
  warning: { gap: spacing.md, backgroundColor: colors.lilac, borderColor: colors.lilac },
  list: { gap: spacing.xs },
  track: {
    height: spacing.sm,
    borderRadius: radii.pill,
    backgroundColor: colors.primarySoft,
    overflow: 'hidden',
  },
  fill: { height: '100%', borderRadius: radii.pill, backgroundColor: colors.primary },
  missing: {
    minHeight: MIN_TOUCH,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingVertical: spacing.xs,
  },
  profileRow: {
    minHeight: MIN_TOUCH,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: spacing.sm,
  },
});
