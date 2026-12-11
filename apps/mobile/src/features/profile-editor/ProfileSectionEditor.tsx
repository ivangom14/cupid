import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  Screen,
  ScreenHeader,
} from '@/components';
import { spacing } from '@/design';
import {
  profileToFormValues,
  roleFlags,
  type FieldError,
  type MyProfile,
  type ProfileFormValues,
  type WizardStepId,
} from '@/domain/profile';
import { useSession } from '@/session/SessionProvider';

import { ConsentCard, useSensitiveConsent } from './consent';
import { classifySaveError } from './saveErrors';
import {
  CONNECTION_ERROR_MESSAGE,
  DEMO_PROFILE_NOTE,
  SAVE_ERROR_MESSAGE,
  VERSION_CONFLICT_MESSAGE,
  STEP_TITLES,
  ensurePreferences,
  toProfileInput,
  validateStep,
} from './formModel';
import { useIsServerSource, useMyProfile, useSaveProfile, useUpdatePreferences } from './hooks';
import { confirmDiscardNative, leave } from './navigation';
import { StepContent } from './steps/StepContent';

export const EDITABLE_SECTIONS = [
  'basics',
  'photos',
  'about',
  'preferences',
  'prompts',
] as const satisfies readonly WizardStepId[];

export type EditableSection = (typeof EDITABLE_SECTIONS)[number];

export const isEditableSection = (value: unknown): value is EditableSection =>
  EDITABLE_SECTIONS.some((s) => s === value);

/** Edición de una sección del perfil (`/profile/edit/[section]`). */
export function ProfileSectionEditor({ section }: { section: string | undefined }) {
  const router = useRouter();
  const profile = useMyProfile();
  const header = <ScreenHeader title="Editar perfil" />;

  if (!isEditableSection(section)) {
    return (
      <Screen header={header}>
        <ErrorState message="Esta sección no existe." onRetry={() => leave(router)} />
      </Screen>
    );
  }
  if (profile.isPending) {
    return (
      <Screen header={header}>
        <LoadingState />
      </Screen>
    );
  }
  if (profile.isError) {
    return (
      <Screen header={header}>
        <ErrorState
          message="No hemos podido cargar tu perfil."
          onRetry={() => void profile.refetch()}
        />
      </Screen>
    );
  }
  if (!profile.data) {
    return (
      <Screen header={header}>
        <EmptyState
          title="Aún no tienes perfil"
          message="Créalo en un par de minutos para poder editarlo."
          actionLabel="Crear mi perfil"
          onAction={() => router.replace('/profile/setup')}
        />
      </Screen>
    );
  }
  return <SectionBody key={section} section={section} profile={profile.data} />;
}

function SectionBody({ section, profile }: { section: EditableSection; profile: MyProfile }) {
  const router = useRouter();
  const { roles } = useSession();
  const server = useIsServerSource();
  const profileQuery = useMyProfile();
  // Control optimista (cuentas): versión vista por última vez; se actualiza ante un conflicto.
  const [versions, setVersions] = useState({
    profile: profile.version,
    preferences: profile.preferencesVersion,
  });
  const saveProfile = useSaveProfile(
    server && versions.profile !== undefined ? { expectedVersion: versions.profile } : undefined,
  );
  const updatePreferences = useUpdatePreferences(
    server && versions.preferences !== undefined
      ? { expectedVersion: versions.preferences }
      : undefined,
  );
  const consent = useSensitiveConsent();
  const [consentOpen, setConsentOpen] = useState(false);
  const today = useMemo(() => new Date(), []);
  const seeking = roleFlags(roles).seeking;

  const initial = useMemo(() => {
    const base = profileToFormValues(profile);
    return section === 'preferences' ? ensurePreferences(base, today) : base;
  }, [profile, section, today]);
  const [values, setValues] = useState<ProfileFormValues>(initial);
  const [errors, setErrors] = useState<FieldError[]>([]);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [confirming, setConfirming] = useState(false);

  // En cuentas las fotos se guardan al momento en el servidor: no cuentan como cambios pendientes.
  const comparable = (v: ProfileFormValues) => JSON.stringify(server ? { ...v, photos: [] } : v);
  const dirty = comparable(values) !== comparable(initial);
  const ctx = { seeking, today, requireCityId: server };

  const onChange = (patch: Partial<ProfileFormValues>) => {
    const next = { ...values, ...patch };
    setValues(next);
    setSaveError(null);
    if (errors.length > 0) setErrors(validateStep(section, next, ctx));
  };

  const cancel = () => {
    if (!dirty) return leave(router);
    if (!confirmDiscardNative(() => leave(router))) setConfirming(true);
  };

  const save = async () => {
    const found = validateStep(section, values, ctx);
    setErrors(found);
    if (found.length > 0) return;
    // Cuentas: las fotos ya están guardadas en el servidor; no hay nada más que enviar.
    if (server && section === 'photos') return leave(router);
    setSaving(true);
    setSaveError(null);
    try {
      if (section === 'preferences') {
        const prefs = ensurePreferences(values, today).preferences;
        if (prefs) await updatePreferences.mutateAsync(prefs);
      } else {
        await saveProfile.mutateAsync(toProfileInput(values));
      }
      leave(router);
    } catch (error) {
      const failure = classifySaveError(error);
      switch (failure.kind) {
        case 'validation':
          setErrors(failure.errors);
          break;
        case 'conflict': {
          setSaveError(VERSION_CONFLICT_MESSAGE);
          // Recarga la versión más reciente; lo escrito se conserva para que decida guardar de nuevo.
          const fresh = await profileQuery.refetch().catch(() => null);
          setVersions({
            profile: fresh?.data?.version ?? failure.currentVersion ?? undefined,
            preferences: fresh?.data?.preferencesVersion,
          });
          break;
        }
        case 'consent':
          setConsentOpen(true);
          break;
        case 'connection':
          setSaveError(CONNECTION_ERROR_MESSAGE);
          break;
        default:
          setSaveError(SAVE_ERROR_MESSAGE);
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Screen
      testID={`profile-edit-${section}`}
      header={<ScreenHeader title="Editar perfil" />}
      footer={
        <View style={styles.footer}>
          <Button
            label="Cancelar"
            variant="secondary"
            onPress={cancel}
            disabled={saving}
            style={styles.flex}
            testID="edit-cancel"
          />
          <Button
            label="Guardar"
            onPress={() => void save()}
            loading={saving}
            style={styles.flex}
            testID="edit-save"
          />
        </View>
      }
    >
      <AppText variant="h2" accessibilityRole="header">
        {STEP_TITLES[section]}
      </AppText>
      {confirming ? (
        <Card style={styles.confirm} testID="edit-discard-confirm">
          <AppText variant="title" accessibilityRole="alert">
            ¿Descartar los cambios?
          </AppText>
          <AppText variant="body" tone="muted">
            Los cambios sin guardar se perderán.
          </AppText>
          <View style={styles.footer}>
            <Button
              label="Seguir editando"
              variant="secondary"
              onPress={() => setConfirming(false)}
              style={styles.flex}
              testID="edit-keep"
            />
            <Button
              label="Descartar"
              onPress={() => leave(router)}
              style={styles.flex}
              testID="edit-discard"
            />
          </View>
        </Card>
      ) : null}
      {saveError ? (
        <AppText
          variant="bodyStrong"
          tone="onAccentSoft"
          accessibilityRole="alert"
          testID="edit-save-error"
        >
          {saveError}
        </AppText>
      ) : null}
      <StepContent
        step={section}
        values={values}
        onChange={onChange}
        errors={errors}
        today={today}
        seeking={seeking}
        birthDateReadOnly={server}
        showGender={!server || seeking}
      />
      {consentOpen ? (
        <ConsentCard
          onGrant={consent.grant}
          onGranted={() => setConsentOpen(false)}
          onDismiss={() => setConsentOpen(false)}
        />
      ) : null}
      {server ? null : (
        <AppText variant="caption" tone="subtle" style={styles.note}>
          {DEMO_PROFILE_NOTE}
        </AppText>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  footer: { flexDirection: 'row', gap: spacing.sm },
  confirm: { gap: spacing.md },
  note: { textAlign: 'center' },
});
