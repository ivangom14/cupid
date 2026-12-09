import { useRouter } from 'expo-router';
import { useContext, useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  ErrorState,
  LoadingState,
  Screen,
  ScreenHeader,
  StepProgress,
} from '@/components';
import { MIN_TOUCH, spacing } from '@/design';
import { firstAllowedTab } from '@/domain';
import {
  ProfileValidationError,
  emptyFormValues,
  partsFromBirthDate,
  profileToFormValues,
  roleFlags,
  type FieldError,
  type MyProfile,
  type ProfileDraft,
  type ProfileFormValues,
  type RoleFlags,
  type WizardStepId,
} from '@/domain/profile';
import { AuthContext } from '@/session/authContext';
import { useSession } from '@/session/SessionProvider';

import {
  DEMO_PROFILE_NOTE,
  SAVE_ERROR_MESSAGE,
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
  useMyProfile,
  useProfileDraft,
  useSaveDraft,
  useSaveProfile,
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
  const draft = useProfileDraft();
  const profile = useMyProfile();
  if (draft.isPending || profile.isPending) return <Loading />;
  if (draft.isError || profile.isError) {
    return (
      <Screen header={<ScreenHeader title="Tu perfil" />}>
        <ErrorState
          message="No hemos podido cargar tu perfil."
          onRetry={() => {
            void draft.refetch();
            void profile.refetch();
          }}
        />
      </Screen>
    );
  }
  return <WizardBody draft={draft.data} profile={profile.data} />;
}

/** Retardo del autoguardado del borrador tras el último cambio. */
export const DRAFT_AUTOSAVE_MS = 600;

function initialRoles(roles: readonly ('cupid' | 'candidate')[]): RoleFlags {
  const flags = roleFlags(roles);
  return flags.cupid || flags.seeking ? flags : { cupid: true, seeking: false };
}

function WizardBody({ draft, profile }: { draft: ProfileDraft | null; profile: MyProfile | null }) {
  const router = useRouter();
  const { roles, setRoles, onboardingSeen } = useSession();
  const saveDraft = useSaveDraft();
  const discardDraft = useDiscardDraft();
  const saveProfile = useSaveProfile();
  const updatePreferences = useUpdatePreferences();
  const today = useMemo(() => new Date(), []);
  // Fase 3: la fecha declarada en la cuenta se precarga (editable; no bloquea el asistente).
  const accountBirthDate = useContext(AuthContext)?.account?.birthDate ?? null;

  const [flags, setFlags] = useState<RoleFlags>(() => initialRoles(roles));
  const [values, setValues] = useState<ProfileFormValues>(() => {
    const initial = draft?.values ?? (profile ? profileToFormValues(profile) : emptyFormValues());
    const { day, month, year } = initial.birthDate;
    const base =
      accountBirthDate && !day && !month && !year
        ? { ...initial, birthDate: partsFromBirthDate(accountBirthDate) }
        : initial;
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
  const [submitting, setSubmitting] = useState(false);

  const stepIndex = Math.min(index, steps.length - 1);
  const stepId: WizardStepId = steps[stepIndex] ?? 'basics';
  const isLast = stepIndex === steps.length - 1;
  const ctx = (seeking = flags.seeking) => ({ seeking, today });
  const stepErrors = useMemo(
    () => validateStep(stepId, values, { seeking: flags.seeking, today }),
    [stepId, values, flags.seeking, today],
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
    void setRoles(rolesFromFlags(nextFlags));
    try {
      await saveDraft.mutateAsync({ step, values: next, updatedAt: new Date().toISOString() });
    } catch {
      // Guardar el borrador es best-effort: no debe impedir avanzar.
    }
  };

  // Autoguardado del borrador mientras se escribe (además de en cada cambio de paso): cerrar la app
  // a mitad de un paso no pierde lo introducido. Se omite el primer render (nada que guardar).
  const dirty = useRef(false);
  const saveDraftAsync = saveDraft.mutateAsync;
  useEffect(() => {
    if (!dirty.current) return;
    const timer = setTimeout(() => {
      saveDraftAsync({ step: stepId, values, updatedAt: new Date().toISOString() }).catch(
        () => undefined,
      );
    }, DRAFT_AUTOSAVE_MS);
    return () => clearTimeout(timer);
  }, [values, stepId, saveDraftAsync]);

  const onChange = (patch: Partial<ProfileFormValues>) => {
    dirty.current = true;
    const next = { ...values, ...patch };
    setValues(next);
    setSaveError(null);
    setServerErrors([]);
    for (const key of Object.keys(patch) as (keyof ProfileFormValues)[]) {
      // Las preferencias se marcan desde el propio paso (los deslizadores no «tocan» los géneros).
      if (key !== 'preferences') touch(key);
    }
  };

  const onRoleChange = (role: 'cupid' | 'seeking', enabled: boolean) => {
    const next = { ...flags, [role]: enabled };
    if (!next.cupid && !next.seeking) {
      setRolesError(errorMessage('required', 'roles'));
      return;
    }
    setRolesError(null);
    setFlags(next);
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
      router.replace(
        flags.cupid && !onboardingSeen ? '/onboarding' : `/${firstAllowedTab(finalRoles)}`,
      );
    } catch (error) {
      if (error instanceof ProfileValidationError && error.errors.length > 0) {
        setServerErrors(error.errors);
        setAttempted(true);
        const first = error.errors[0];
        const target = first ? steps.indexOf(stepOfField(first.field)) : -1;
        if (target >= 0) setIndex(target);
      } else {
        setSaveError(SAVE_ERROR_MESSAGE);
      }
    } finally {
      setSubmitting(false);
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
    await persist(stepId, values);
    router.replace(`/${firstAllowedTab(rolesFromFlags(flags))}`);
  };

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
        </View>
      }
      footer={
        <View style={styles.footerBox}>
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
      />
      <AppText variant="caption" tone="subtle" style={styles.note} testID="wizard-demo-note">
        {DEMO_PROFILE_NOTE}
      </AppText>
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
});
