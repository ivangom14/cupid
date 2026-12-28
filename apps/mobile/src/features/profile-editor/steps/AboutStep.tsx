import { StyleSheet, View } from 'react-native';

import { AppText, FieldErrorText, FormSection, TextField } from '@/components';
import { spacing } from '@/design';
import { PROFILE_LIMITS as L } from '@/domain/profile';

import { fieldMessage } from '../formModel';
import { InterestPicker } from './InterestPicker';
import type { StepProps } from './types';

export function AboutStep({ values, onChange, errors }: StepProps) {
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
        label="A qué te dedicas"
        value={values.occupation}
        onChangeText={(occupation) => onChange({ occupation })}
        maxLength={L.occupationMax}
        optional
        error={fieldMessage(errors, 'about.occupation')}
        testID="field-occupation"
      />

      <FormSection
        title="Intereses"
        description={`Elige hasta ${L.interestsMax}. Puedes seguir aunque no elijas ninguno.`}
        badge={`${interestCount}/${L.interestsMax}`}
        testID="section-interests"
      >
        {interestCount < L.interestsRecommended ? (
          <AppText variant="caption" tone="muted" testID="interests-hint">
            {`Con ${L.interestsRecommended} o más te conocerán mejor`}
          </AppText>
        ) : null}
        <FieldErrorText message={fieldMessage(errors, 'about.interests')} />
        <InterestPicker
          selected={values.interests}
          onChange={(interests) => onChange({ interests })}
        />
      </FormSection>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xl },
});
