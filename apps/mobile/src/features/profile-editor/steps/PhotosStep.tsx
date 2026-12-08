import { StyleSheet, View } from 'react-native';

import { AppText, FieldErrorText } from '@/components';
import { spacing } from '@/design';
import { PROFILE_LIMITS as L } from '@/domain/profile';
import { PhotoManager } from '@/features/profile-photos';

import { fieldMessage } from '../formModel';
import type { StepProps } from './types';

export function PhotosStep({
  values,
  onChange,
  errors,
  seeking,
}: StepProps & { seeking: boolean }) {
  return (
    <View style={styles.wrap} testID="step-photos">
      <AppText variant="body" tone="muted">
        {seeking
          ? 'Añade al menos una foto para que otras personas te conozcan. La primera es la principal.'
          : 'Las fotos son opcionales. La primera es la principal.'}
      </AppText>
      <PhotoManager
        photos={values.photos}
        max={L.photosMax}
        displayName={values.firstName.trim() || undefined}
        onChange={(photos) => onChange({ photos })}
        testID="photo-manager"
      />
      <FieldErrorText message={fieldMessage(errors, 'photos')} testID="photos-error" />
    </View>
  );
}

const styles = StyleSheet.create({ wrap: { gap: spacing.lg } });
