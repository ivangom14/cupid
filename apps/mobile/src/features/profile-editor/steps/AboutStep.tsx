import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, ChoiceChips, FieldErrorText, FormSection, TextField } from '@/components';
import { colors, spacing } from '@/design';
import {
  PROFILE_CATALOG,
  PROFILE_LIMITS as L,
  interestsByCategory,
  lifestyleByCategory,
  type InterestId,
  type LifestyleId,
  type TraitId,
} from '@/domain/profile';

import { fieldMessage } from '../formModel';
import type { StepProps } from './types';

const TRAIT_OPTIONS = PROFILE_CATALOG.traits.map((t) => ({ id: t.id, label: t.label }));

export function AboutStep({ values, onChange, errors }: StepProps) {
  const [interestLimit, setInterestLimit] = useState(false);
  const [lifestyleLimit, setLifestyleLimit] = useState(false);
  const [traitLimit, setTraitLimit] = useState(false);
  const interestCount = values.interests.length;

  return (
    <View style={styles.wrap} testID="step-about">
      <TextField
        label="Sobre ti"
        value={values.bio}
        onChangeText={(bio) => onChange({ bio })}
        maxLength={L.bioMax}
        multiline
        optional
        helper="Cuéntanos algo breve y real."
        error={fieldMessage(errors, 'about.bio')}
        testID="field-bio"
      />
      <TextField
        label="Profesión"
        value={values.occupation}
        onChangeText={(occupation) => onChange({ occupation })}
        maxLength={L.occupationMax}
        optional
        error={fieldMessage(errors, 'about.occupation')}
        testID="field-occupation"
      />

      <FormSection
        title="Intereses"
        description={`Elige hasta ${L.interestsMax}. Te recomendamos al menos ${L.interestsRecommended}.`}
        badge={`${interestCount}/${L.interestsMax}`}
        testID="section-interests"
      >
        {interestCount < L.interestsRecommended ? (
          <AppText variant="caption" tone="muted" testID="interests-hint">
            {`Elige al menos ${L.interestsRecommended} para que te conozcan mejor`}
          </AppText>
        ) : null}
        {interestLimit ? (
          <AppText
            variant="caption"
            tone="onAccentSoft"
            accessibilityRole="alert"
            testID="interests-limit"
          >
            {`Máximo ${L.interestsMax} intereses. Quita alguno para elegir otro.`}
          </AppText>
        ) : null}
        <FieldErrorText message={fieldMessage(errors, 'about.interests')} />
        {interestsByCategory().map((category) => {
          const chosen = values.interests.filter((id) =>
            category.interests.some((i) => i.id === id),
          ).length;
          return (
            <View key={category.id} style={styles.category}>
              <FormSection
                title={category.label}
                collapsible
                defaultOpen={chosen > 0}
                badge={chosen > 0 ? `${chosen}` : undefined}
                testID={`interests-${category.id}`}
              >
                <ChoiceChips
                  options={category.interests.map((i) => ({ id: i.id, label: i.label }))}
                  selected={values.interests}
                  max={L.interestsMax}
                  onLimitReached={() => setInterestLimit(true)}
                  onChange={(next) => {
                    setInterestLimit(false);
                    onChange({ interests: next as InterestId[] });
                  }}
                  testIDPrefix="interest"
                />
              </FormSection>
            </View>
          );
        })}
      </FormSection>

      <FormSection
        title="Estilo de vida"
        description="Opcional. En los grupos marcados solo puedes elegir una opción."
        testID="section-lifestyle"
      >
        {lifestyleLimit ? (
          <AppText variant="caption" tone="onAccentSoft" accessibilityRole="alert">
            {`Máximo ${L.lifestyleMax} opciones de estilo de vida.`}
          </AppText>
        ) : null}
        <FieldErrorText message={fieldMessage(errors, 'about.lifestyle')} />
        {lifestyleByCategory().map((category) => {
          return (
            <View key={category.id} style={[styles.group, styles.lifestyleGroup]}>
              <AppText variant="label">{category.label}</AppText>
              <ChoiceChips
                options={category.options.map((o) => ({
                  id: o.id,
                  label: o.label,
                  group: category.id,
                }))}
                selected={values.lifestyle}
                exclusiveGroups={category.exclusive ? [category.id] : []}
                max={L.lifestyleMax}
                onLimitReached={() => setLifestyleLimit(true)}
                onChange={(next) => {
                  setLifestyleLimit(false);
                  onChange({ lifestyle: next as LifestyleId[] });
                }}
                testIDPrefix="lifestyle"
              />
            </View>
          );
        })}
      </FormSection>

      <FormSection
        title="Rasgos"
        description={`Opcional. Hasta ${L.traitsMax}.`}
        badge={`${values.traits.length}/${L.traitsMax}`}
        testID="section-traits"
      >
        {traitLimit ? (
          <AppText
            variant="caption"
            tone="onAccentSoft"
            accessibilityRole="alert"
            testID="traits-limit"
          >
            {`Máximo ${L.traitsMax} rasgos. Quita alguno para elegir otro.`}
          </AppText>
        ) : null}
        <FieldErrorText message={fieldMessage(errors, 'about.traits')} />
        <ChoiceChips
          options={TRAIT_OPTIONS}
          selected={values.traits}
          max={L.traitsMax}
          onLimitReached={() => setTraitLimit(true)}
          onChange={(next) => {
            setTraitLimit(false);
            onChange({ traits: next as TraitId[] });
          }}
          testIDPrefix="trait"
        />
      </FormSection>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xl },
  group: { gap: spacing.sm },
  lifestyleGroup: { paddingBottom: spacing.xs },
  // Una línea fina y aire entre categorías de intereses (antes se apilaban pegadas).
  category: {
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingTop: spacing.xs,
    paddingBottom: spacing.sm,
  },
});
