import { useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useContext, useMemo, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  Card,
  ErrorState,
  LoadingState,
  Screen,
  ScreenHeader,
  StepProgress,
} from '@/components';
import { MIN_TOUCH, spacing } from '@/design';
import { firstAllowedTab } from '@/domain';
import {
  emptyFormValues,
  partsFromBirthDate,
  profileToFormValues,
  roleFlags,
  type FieldError,
  type MyPhoto,
  type MyProfile,
  type ProfileDraft,
  type ProfileFormValues,
  type RoleFlags,
  type WizardStepId,
} from '@/domain/profile';
import { AuthContext } from '@/session/authContext';
import { useSession } from '@/session/SessionProvider';

import {
  AUTOSAVE_LABEL,
  DRAFT_AUTOSAVE_MS,
  DRAFT_AUTOSAVE_SERVER_MS,
  useDraftAutosave,
} from './autosave';
import { ConsentCard, useSensitiveConsent } from './consent';
import { useLocalImport } from './localImport';
import { classifySaveError } from './saveErrors';

import {
  CONNECTION_ERROR_MESSAGE,
  DEMO_PROFILE_NOTE,
  SAVE_ERROR_MESSAGE,
  SAVE_LATER_BLOCKED_MESSAGE,
  VERSION_CONFLICT_MESSAGE,
  STEP_TITLES,
  ensurePreferences,
  nextHelpText,
  stepOfField,
  stepsFor,
  toProfileInput,
  validateStep,
  visibleErrors,
} from './formModel';
import {
  useDiscardDraft,
  useIsServerSource,
  useMyProfile,
  useProfileDraft,
  useSaveDraft,
  useSaveProfile,
  useServerPhotos,
  useUpdatePreferences,
} from './hooks';
import { errorMessage } from './messages';
import { rolesFromFlags } from './navigation';
import { StepContent } from './steps/StepContent';

function Loading() {
  return (
    <Screen header={<ScreenHeader title="Tu perfil" />}>
      <LoadingState />
    </Screen>
  );
}

/** Asistente de creación del perfil (`/profile/setup`). */
export function ProfileSetupWizard() {
  const server = useIsServerSource();
  const draft = useProfileDraft();
  const profile = useMyProfile();
  // Cuentas: las fotos del asistente son las del servidor (no las del borrador).
  const photos = useServerPhotos(server);
  if (draft.isPending || profile.isPending || (server && photos.isPending)) return <Loading />;
  if (draft.isError || profile.isError || (server && photos.isError)) {
    return (
      <Screen header={<ScreenHeader title="Tu perfil" />}>
        <ErrorState
          message="No hemos podido cargar tu perfil."
          onRetry={() => {
            void draft.refetch();
            void profile.refetch();
            if (server) void photos.refetch();
          }}
        />
      </Screen>
    );
  }
  return (
    <WizardBody
      draft={draft.data}
      profile={profile.data}
      serverPhotos={server ? (photos.data ?? []) : null}
    />
  );
}

export { DRAFT_AUTOSAVE_MS };

function initialRoles(roles: readonly ('cupid' | 'candidate')[]): RoleFlags {
  const flags = roleFlags(roles);
  return flags.cupid || flags.seeking ? flags : { cupid: true, seeking: false };
}

function WizardBody({
  draft,
  profile,
  serverPhotos,
}: {
  draft: ProfileDraft | null;
  profile: MyProfile | null;
  /** Fotos del servidor (cuentas) o `null` en la demo. */
  serverPhotos: MyPhoto[] | null;
}) {
  const router = useRouter();
  const { roles, setRoles, onboardingSeen } = useSession();
  const server = serverPhotos !== null;
  const saveDraft = useSaveDraft();
  const discardDraft = useDiscardDraft();
  const queryClient = useQueryClient();
  const profileQuery = useMyProfile();
  // Control optimista (cuentas): versiones vistas por última vez; se actualizan ante un conflicto.
  const [versions, setVersions] = useState({
    profile: profile?.version,
    preferences: profile?.preferencesVersion,
  });
  const saveProfile = useSaveProfile(
    server && versions.profile !== undefined ? { expectedVersion: versions.profile } : undefined,
  );
  const updatePreferences = useUpdatePreferences(
    server && versions.preferences !== undefined
      ? { expectedVersion: versions.preferences }
      : undefined,
  );
  const today = useMemo(() => new Date(), []);
  // La fecha de la cuenta: en cuentas es de solo lectura; en la demo se precarga y se puede editar.
  const accountBirthDate = useContext(AuthContext)?.account?.birthDate ?? null;
  const consent = useSensitiveConsent();
  const localImport = useLocalImport(server && profile === null && draft === null);

  const [flags, setFlags] = useState<RoleFlags>(() => initialRoles(roles));
  const [values, setValues] = useState<ProfileFormValues>(() => {
    const initial = draft?.values ?? (profile ? profileToFormValues(profile) : emptyFormValues());
    const { day, month, year } = initial.birthDate;
    const dateSource = accountBirthDate ?? (server ? (profile?.basics.birthDate ?? null) : null);
    const withDate =
      dateSource && (server || (!day && !month && !year))
        ? { ...initial, birthDate: partsFromBirthDate(dateSource) }
        : initial;
    const base = serverPhotos ? { ...withDate, photos: serverPhotos } : withDate;
    return draft?.step === 'preferences' ? ensurePreferences(base, today) : base;
  });
  const steps = stepsFor(flags.seeking);
  const [index, setIndex] = useState(() =>
    Math.max(0, stepsFor(initialRoles(roles).seeking).indexOf(draft?.step ?? 'basics')),
  );
  // Errores del paso: se calculan siempre (bloquean «Siguiente»), pero solo se muestran bajo los
  // campos tocados o tras intentar avanzar.
  const [touched, setTouched] = useState<ReadonlySet<keyof ProfileFormValues>>(new Set());
  const [attempted, setAttempted] = useState(false);
  const [serverErrors, setServerErrors] = useState<FieldError[]>([]);
  const [rolesError, setRolesError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  // «Guardar y seguir luego» exige antes «Lo básico»: sin nombre (y el resto del primer paso) la
  // app quedaría con un perfil vacío («, 34», Cupido sin activar).
  const [saveLaterBlocked, setSaveLaterBlocked] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [consentOpen, setConsentOpen] = useState(false);
  // Importación de datos locales anteriores: pendiente de decidir, usada o descartada.
  const [importState, setImportState] = useState<'pending' | 'used' | 'declined'>('pending');
  const [importNote, setImportNote] = useState<string | null>(null);

  const stepIndex = Math.min(index, steps.length - 1);
  const stepId: WizardStepId = steps[stepIndex] ?? 'basics';
  const isLast = stepIndex === steps.length - 1;
  const ctx = (seeking = flags.seeking) => ({ seeking, today, requireCityId: server });
  const stepErrors = useMemo(
    () => validateStep(stepId, values, { seeking: flags.seeking, today, requireCityId: server }),
    [stepId, values, flags.seeking, today, server],
  );
  const blocked = stepErrors.length > 0;
  const shownErrors = useMemo(
    () => (serverErrors.length > 0 ? serverErrors : visibleErrors(stepErrors, touched, attempted)),
    [serverErrors, stepErrors, touched, attempted],
  );
  const help = blocked ? nextHelpText(stepErrors, values) : null;
  const touch = (key: keyof ProfileFormValues) =>
    setTouched((current) => (current.has(key) ? current : new Set(current).add(key)));

  const persist = async (step: WizardStepId, next: ProfileFormValues, nextFlags = flags) => {
    // En cuentas los roles los decide el servidor: solo se intentan guardar (sin molestar si falla).
    setRoles(rolesFromFlags(nextFlags)).catch(() => undefined);
    try {
      await saveDraft.mutateAsync({ step, values: next, updatedAt: new Date().toISOString() });
    } catch {
      // Guardar el borrador es best-effort: no debe impedir avanzar.
    }
  };

  // Autoguardado del borrador mientras se escribe (además de en cada cambio de paso): cerrar la app
  // a mitad de un paso no pierde lo introducido. Se omite el primer render (nada que guardar).
  // En cuentas espera ≥ 1,5 s y muestra «Guardando… / Cambios guardados / Sin conexión».
  const snapshot = useMemo(() => ({ step: stepId, values }), [stepId, values]);
  const autosave = useDraftAutosave({
    snapshot,
    save: (snap) =>
      saveDraft.mutateAsync({
        step: snap.step,
        values: snap.values,
        updatedAt: new Date().toISOString(),
      }),
    delayMs: server ? DRAFT_AUTOSAVE_SERVER_MS : DRAFT_AUTOSAVE_MS,
    track: server,
  });

  const onChange = (patch: Partial<ProfileFormValues>) => {
    autosave.markDirty();
    const next = { ...values, ...patch };
    setValues(next);
    setSaveError(null);
    setSaveLaterBlocked(false);
    setServerErrors([]);
    for (const key of Object.keys(patch) as (keyof ProfileFormValues)[]) {
      // Las preferencias se marcan desde el propio paso (los deslizadores no «tocan» los géneros).
      if (key !== 'preferences') touch(key);
    }
  };

  const onRoleChange = (role: 'cupid' | 'seeking', enabled: boolean) => {
    // «Busco pareja» exige el consentimiento de datos sensibles: sin él no se activa el rol.
    if (role === 'seeking' && enabled && consent.required && !consent.granted) {
      setConsentOpen(true);
      return;
    }
    const next = { ...flags, [role]: enabled };
    if (!next.cupid && !next.seeking) {
      setRolesError(errorMessage('required', 'roles'));
      return;
    }
    setRolesError(null);
    setFlags(next);
    if (role === 'seeking' && !enabled) setConsentOpen(false);
  };

  const goTo = (target: number) => {
    const id = steps[target];
    if (!id) return;
    const next = id === 'preferences' ? ensurePreferences(values, today) : values;
    setValues(next);
    setTouched(new Set());
    setAttempted(false);
    setServerErrors([]);
    setIndex(target);
    void persist(id, next);
  };

  const applyLocalData = () => {
    const local = localImport.data;
    if (!local) return;
    autosave.markDirty();
    // Precarga sin enviar nada: la fecha es de la cuenta y las fotos no se importan.
    setValues((current) => ({
      ...local.values,
      birthDate: current.birthDate,
      photos: current.photos,
    }));
    setImportState('used');
    setImportNote(
      local.hadPhotos
        ? 'Hemos cargado tus datos guardados en este dispositivo. Las fotos no se importan: vuelve a añadirlas en el paso de fotos.'
        : 'Hemos cargado tus datos guardados en este dispositivo. Revísalos antes de guardar.',
    );
  };

  const startFresh = async () => {
    setImportState('declined');
    await localImport.clear();
  };

  const refreshAfterConflict = async (currentVersion: number | null) => {
    // Recarga la versión más reciente; lo que se estaba escribiendo se conserva en el formulario.
    const fresh = await profileQuery.refetch();
    const data = fresh.data;
    setVersions({
      profile: data?.version ?? currentVersion ?? undefined,
      preferences: data?.preferencesVersion,
    });
    void queryClient.invalidateQueries({ queryKey: ['me', 'photos'] });
  };

  const finish = async () => {
    for (const [i, id] of steps.entries()) {
      const found = validateStep(id, values, ctx());
      if (found.length > 0) {
        setAttempted(true);
        setIndex(i);
        return;
      }
    }
    setSubmitting(true);
    setSaveError(null);
    try {
      await saveProfile.mutateAsync(toProfileInput(values));
      if (flags.seeking) {
        const prefs = ensurePreferences(values, today).preferences;
        if (prefs) await updatePreferences.mutateAsync(prefs);
      }
      const finalRoles = rolesFromFlags(flags);
      await setRoles(finalRoles);
      await discardDraft.mutateAsync();
      // Guardado con éxito en el servidor: ya no hace falta lo guardado en este dispositivo.
      if (server) await localImport.clear();
      router.replace(
        flags.cupid && !onboardingSeen ? '/onboarding' : `/${firstAllowedTab(finalRoles)}`,
      );
    } catch (error) {
      await handleSaveFailure(error);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSaveFailure = async (error: unknown) => {
    const failure = classifySaveError(error);
    switch (failure.kind) {
      case 'validation': {
        setServerErrors(failure.errors);
        setAttempted(true);
        const first = failure.errors[0];
        const target = first ? steps.indexOf(stepOfField(first.field)) : -1;
        if (target >= 0) setIndex(target);
        break;
      }
      case 'conflict':
        setSaveError(VERSION_CONFLICT_MESSAGE);
        await refreshAfterConflict(failure.currentVersion).catch(() => undefined);
        break;
      case 'consent':
        setConsentOpen(true);
        setFlags((f) => ({ ...f, seeking: false }));
        setIndex(0);
        break;
      case 'connection':
        setSaveError(CONNECTION_ERROR_MESSAGE);
        break;
      default:
        setSaveError(SAVE_ERROR_MESSAGE);
    }
  };

  const next = () => {
    // Con errores el botón está desactivado; si algo llega hasta aquí solo se enseñan los errores.
    if (blocked) {
      setAttempted(true);
      return;
    }
    if (isLast) void finish();
    else goTo(stepIndex + 1);
  };

  const saveForLater = async () => {
    if (submitting) return;
    // Sin «Lo básico» completo no se sale: se vuelve a ese paso y se enseñan sus errores.
    if (validateStep('basics', values, ctx()).length > 0) {
      setSaveLaterBlocked(true);
      setAttempted(true);
      setServerErrors([]);
      setIndex(Math.max(0, steps.indexOf('basics')));
      return;
    }
    setSubmitting(true);
    setSaveError(null);
    try {
      // Se guarda el perfil (no solo el borrador): las pestañas leen el perfil, no el borrador.
      await saveProfile.mutateAsync(toProfileInput(values));
      await persist(stepId, values);
      router.replace(`/${firstAllowedTab(rolesFromFlags(flags))}`);
    } catch (error) {
      await handleSaveFailure(error);
    } finally {
      setSubmitting(false);
    }
  };

  const offerImport =
    server && importState === 'pending' && stepId === 'basics' && localImport.data;

  return (
    <Screen
      key={stepId}
      testID="profile-wizard"
      header={
        <View style={styles.header}>
          <ScreenHeader title="Tu perfil" />
          <View style={styles.headerRow}>
            <View style={styles.flex}>
              {steps.length > 1 ? (
                <StepProgress
                  current={stepIndex + 1}
                  total={steps.length}
                  testID="wizard-progress"
                />
              ) : null}
            </View>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Guardar y seguir luego"
              onPress={() => void saveForLater()}
              testID="wizard-save-later"
              style={styles.link}
            >
              <AppText variant="label" tone="primary">
                Guardar y seguir luego
              </AppText>
            </Pressable>
          </View>
          {server && autosave.status !== 'idle' ? (
            <AppText
              variant="caption"
              tone={
                autosave.status === 'saved' || autosave.status === 'saving' ? 'muted' : 'accent'
              }
              accessibilityLiveRegion="polite"
              testID="wizard-autosave-status"
            >
              {AUTOSAVE_LABEL[autosave.status]}
            </AppText>
          ) : null}
        </View>
      }
      footer={
        <View style={styles.footerBox}>
          {saveLaterBlocked ? (
            <AppText
              variant="caption"
              tone="accent"
              accessibilityLiveRegion="polite"
              testID="wizard-save-later-blocked"
            >
              {SAVE_LATER_BLOCKED_MESSAGE}
            </AppText>
          ) : null}
          {help ? (
            <AppText
              variant="caption"
              tone="muted"
              accessibilityLiveRegion="polite"
              testID="wizard-next-help"
            >
              {help}
            </AppText>
          ) : null}
          <View style={styles.footer}>
            {stepIndex > 0 ? (
              <Button
                label="Atrás"
                variant="secondary"
                onPress={() => goTo(stepIndex - 1)}
                disabled={submitting}
                style={styles.flex}
                testID="wizard-back"
              />
            ) : null}
            {/* Desactivado, pero no un callejón sin salida: tocarlo enseña los errores bajo cada
                campo y la línea de ayuda dice qué falta. */}
            {/* Sin `disabled` en el envoltorio: en web se traduciría en `aria-disabled` sobre un
                ancestro del botón activo (engaña a lectores de pantalla y automatización). Solo
                responde cuando el botón interior está bloqueado y no reclama el toque. */}
            <Pressable
              accessible={false}
              onPress={blocked ? () => setAttempted(true) : undefined}
              style={styles.flex}
            >
              <Button
                label={isLast ? 'Guardar perfil' : 'Siguiente'}
                onPress={next}
                loading={submitting}
                disabled={blocked}
                accessibilityHint={help ?? undefined}
                testID={isLast ? 'wizard-save' : 'wizard-next'}
              />
            </Pressable>
          </View>
        </View>
      }
    >
      <AppText variant="h2" accessibilityRole="header" testID="wizard-step-title">
        {STEP_TITLES[stepId]}
      </AppText>
      {offerImport ? (
        <Card style={styles.offer} testID="local-import-offer">
          <AppText variant="title" accessibilityRole="header">
            Tienes datos guardados en este dispositivo
          </AppText>
          <AppText variant="body" tone="muted">
            Puedes usarlos para rellenar tu perfil; no se envía nada hasta que lo guardes. Las fotos
            no se importan.
          </AppText>
          <Button
            label="Usar los datos guardados en este dispositivo"
            variant="secondary"
            onPress={applyLocalData}
            testID="local-import-use"
          />
          <Button
            label="Empezar de cero"
            variant="ghost"
            onPress={() => void startFresh()}
            testID="local-import-fresh"
          />
        </Card>
      ) : null}
      {importNote ? (
        <AppText variant="caption" tone="muted" testID="local-import-note">
          {importNote}
        </AppText>
      ) : null}
      {saveError ? (
        <View style={styles.error} accessibilityRole="alert" testID="wizard-save-error">
          <AppText variant="bodyStrong" tone="onAccentSoft">
            {saveError}
          </AppText>
        </View>
      ) : null}
      <StepContent
        step={stepId}
        values={values}
        onChange={onChange}
        errors={shownErrors}
        today={today}
        onTouch={touch}
        flags={flags}
        onRoleChange={onRoleChange}
        rolesError={rolesError}
        birthDateReadOnly={server}
        showGender={!server || flags.seeking}
      />
      {consentOpen && stepId === 'basics' ? (
        <ConsentCard
          onGrant={consent.grant}
          onGranted={() => {
            setConsentOpen(false);
            setFlags((f) => ({ ...f, seeking: true }));
          }}
          onDismiss={() => setConsentOpen(false)}
        />
      ) : null}
      {server ? null : (
        <AppText variant="caption" tone="subtle" style={styles.note} testID="wizard-demo-note">
          {DEMO_PROFILE_NOTE}
        </AppText>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  header: { gap: spacing.xs },
  headerRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  link: { minHeight: MIN_TOUCH, justifyContent: 'center', maxWidth: '55%' },
  footerBox: { gap: spacing.xs + 2 },
  footer: { flexDirection: 'row', gap: spacing.sm },
  note: { textAlign: 'center' },
  error: { gap: spacing.xs },
  offer: { gap: spacing.sm },
});
