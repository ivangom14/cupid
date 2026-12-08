import { StyleSheet, View } from 'react-native';

import {
  AppText,
  ChoiceChips,
  FieldErrorText,
  FormSection,
  NumberStepper,
  ToggleRow,
} from '@/components';
import { spacing } from '@/design';
import type { RelationshipIntent } from '@/domain';
import {
  PROFILE_CATALOG,
  PROFILE_LIMITS as L,
  type Gender,
  type SearchPreferences,
} from '@/domain/profile';

import { ensurePreferences, fieldMessage } from '../formModel';
import type { StepProps } from './types';

const GENDER_OPTIONS = PROFILE_CATALOG.genders.map((g) => ({ id: g.id, label: g.label }));
const INTENT_OPTIONS = PROFILE_CATALOG.intents.map((i) => ({ id: i.id, label: i.label }));
const DISTANCE_OPTIONS = L.distanceOptionsKm.map((km) => ({ id: String(km), label: `${km} km` }));

export function PreferencesStep({ values, onChange, errors, today }: StepProps) {
  const prefs = ensurePreferences(values, today).preferences as SearchPreferences;
  const update = (patch: Partial<SearchPreferences>) =>
    onChange({ preferences: { ...prefs, ...patch } });
  const strict = (key: keyof SearchPreferences['strict'], value: boolean) =>
    update({ strict: { ...prefs.strict, [key]: value } });
  const ageError =
    fieldMessage(errors, 'preferences.ageMin') ?? fieldMessage(errors, 'preferences.ageMax');

  return (
    <View style={styles.wrap} testID="step-preferences">
      <View style={styles.notice} accessibilityRole="summary">
        <AppText variant="bodyStrong">Solo tú ves tus preferencias</AppText>
        <AppText variant="caption" tone="muted">
          No aparecen en tu perfil. Siempre se respetan la mayoría de edad y que el interés sea
          mutuo.
        </AppText>
      </View>

      <FormSection title="Géneros que quieres conocer">
        <ChoiceChips
          options={GENDER_OPTIONS}
          selected={prefs.genders}
          onChange={(genders) => update({ genders: genders as Gender[] })}
          accessibilityLabel="Géneros que quieres conocer"
          testIDPrefix="pref-gender"
        />
        <FieldErrorText
          message={fieldMessage(errors, 'preferences.genders')}
          testID="pref-genders-error"
        />
      </FormSection>

      <FormSection title="Edad">
        <NumberStepper
          label="Edad mínima"
          value={prefs.ageMin}
          min={L.minAge}
          max={L.maxAge}
          onChange={(ageMin) => update({ ageMin })}
          testID="pref-age-min"
        />
        <NumberStepper
          label="Edad máxima"
          value={prefs.ageMax}
          min={L.minAge}
          max={L.maxAge}
          onChange={(ageMax) => update({ ageMax })}
          testID="pref-age-max"
        />
        <FieldErrorText message={ageError} testID="pref-age-error" />
        <ToggleRow
          title="Edad imprescindible"
          description="Si lo activas, nunca se te propondrán personas fuera de este rango."
          value={prefs.strict.age}
          onValueChange={(v) => strict('age', v)}
          testID="strict-age"
        />
      </FormSection>

      <FormSection title="Distancia máxima">
        <ChoiceChips
          mode="single"
          options={DISTANCE_OPTIONS}
          selected={[String(prefs.maxDistanceKm)]}
          onChange={([km]) => update({ maxDistanceKm: Number(km) })}
          accessibilityLabel="Distancia máxima"
          testIDPrefix="pref-distance"
        />
        <FieldErrorText message={fieldMessage(errors, 'preferences.maxDistanceKm')} />
        <ToggleRow
          title="Distancia imprescindible"
          description="Si lo activas, se descartan personas más lejos de esta distancia."
          value={prefs.strict.distance}
          onValueChange={(v) => strict('distance', v)}
          testID="strict-distance"
        />
      </FormSection>

      <FormSection title="Qué buscan" description="Si no eliges ninguna, te vale cualquiera.">
        <ChoiceChips
          options={INTENT_OPTIONS}
          selected={prefs.intents ?? []}
          onChange={(intents) => update({ intents: intents as RelationshipIntent[] })}
          accessibilityLabel="Intenciones compatibles"
          testIDPrefix="pref-intent"
        />
        <ToggleRow
          title="Intención imprescindible"
          description="Si lo activas, solo se te propondrán personas con estas intenciones."
          value={prefs.strict.intent}
          onValueChange={(v) => strict('intent', v)}
          testID="strict-intent"
        />
      </FormSection>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xl },
  notice: { gap: spacing.xs },
});
