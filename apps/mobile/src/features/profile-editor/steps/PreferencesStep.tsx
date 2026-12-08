import { StyleSheet, View } from 'react-native';

import {
  AppText,
  FieldErrorText,
  FormSection,
  OptionRows,
  RangeSlider,
  Slider,
} from '@/components';
import { spacing } from '@/design';
import {
  PROFILE_CATALOG,
  PROFILE_LIMITS as L,
  type Gender,
  type SearchPreferences,
} from '@/domain/profile';

import { ensurePreferences, fieldMessage } from '../formModel';
import type { StepProps } from './types';

/** Opciones en plural para «¿A quién te gustaría conocer?» (el catálogo las tiene en singular). */
const PLURAL_LABELS: Record<string, string> = {
  man: 'Hombres',
  woman: 'Mujeres',
  nonbinary: 'Personas no binarias',
  another: 'Otras identidades',
};
const KNOWN = PROFILE_CATALOG.genders.map((g) => ({
  id: g.id,
  label: PLURAL_LABELS[g.id] ?? g.label,
}));
const GENDER_OPTIONS = ['man', 'woman', 'nonbinary', 'another']
  .map((id) => KNOWN.find((g) => g.id === id))
  .filter((g): g is { id: Gender; label: string } => g !== undefined);
const ANY_OPTION = [{ id: 'any', label: 'Cualquier género' }];

const UNIT_AGE = 'años';
const UNIT_DISTANCE = 'km';

export function PreferencesStep({ values, onChange, errors, today, onTouch }: StepProps) {
  const prefs = ensurePreferences(values, today).preferences as SearchPreferences;
  const update = (patch: Partial<SearchPreferences>) =>
    onChange({ preferences: { ...prefs, ...patch } });

  /** «Cualquier género» y los géneros concretos son excluyentes. */
  const toggleGender = (id: string) => {
    onTouch?.('preferences');
    if (id === 'any') {
      update({ anyGender: !prefs.anyGender, genders: [] });
      return;
    }
    const gender = id as Gender;
    const genders = prefs.genders.includes(gender)
      ? prefs.genders.filter((g) => g !== gender)
      : [...prefs.genders, gender];
    update({ genders, anyGender: false });
  };

  const ageError =
    fieldMessage(errors, 'preferences.ageMin') ?? fieldMessage(errors, 'preferences.ageMax');
  const sliderMin = L.distanceSliderMinKm;

  return (
    <View style={styles.wrap} testID="step-preferences">
      <View style={styles.notice} accessibilityRole="summary">
        <AppText variant="bodyStrong">Solo tú ves tus preferencias</AppText>
        <AppText variant="caption" tone="muted">
          No aparecen en tu perfil. La edad y la distancia son límites: no se te propondrá a nadie
          fuera de ellos. Siempre se respetan la mayoría de edad y que el interés sea mutuo.
        </AppText>
      </View>

      <FormSection
        title="¿A quién te gustaría conocer?"
        description="Puedes elegir varias opciones."
      >
        <OptionRows
          mode="checkbox"
          options={GENDER_OPTIONS}
          selected={prefs.genders}
          onPress={toggleGender}
          accessibilityLabel="¿A quién te gustaría conocer?"
          testIDPrefix="pref-gender"
        />
        <OptionRows
          mode="checkbox"
          options={ANY_OPTION}
          selected={prefs.anyGender ? ['any'] : []}
          onPress={toggleGender}
          accessibilityLabel="Cualquier género"
          testIDPrefix="pref-gender"
        />
        <FieldErrorText
          message={fieldMessage(errors, 'preferences.genders')}
          testID="pref-genders-error"
        />
      </FormSection>

      <FormSection title="Edad">
        <RangeSlider
          label="Edad"
          value={[prefs.ageMin, prefs.ageMax]}
          min={L.minAge}
          max={L.maxAge}
          unit={UNIT_AGE}
          thumbLabels={['Edad mínima', 'Edad máxima']}
          shortLabels={['Mínima', 'Máxima']}
          thumbTestIDs={['pref-age-min', 'pref-age-max']}
          onChange={([ageMin, ageMax]) => update({ ageMin, ageMax })}
          error={ageError}
          testID="pref-age-range"
        />
      </FormSection>

      <FormSection title="Distancia máxima">
        <Slider
          label="Distancia máxima"
          value={prefs.maxDistanceKm}
          min={sliderMin}
          max={L.distanceMaxKm}
          step={L.distanceStepKm}
          unit={UNIT_DISTANCE}
          onChange={(maxDistanceKm) => update({ maxDistanceKm })}
          error={fieldMessage(errors, 'preferences.maxDistanceKm')}
          testID="pref-distance"
        />
      </FormSection>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xl },
  notice: { gap: spacing.xs },
});
