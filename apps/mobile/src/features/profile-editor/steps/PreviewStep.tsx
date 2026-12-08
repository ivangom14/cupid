import { useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, Chip, ProfileDetailSheet } from '@/components';
import { spacing } from '@/design';
import { intentLabel } from '@/domain';

import { valuesToPublicProfile } from '../formModel';
import type { StepProps } from './types';

/** Resumen de cómo verán el perfil otras personas (nunca fecha exacta, género ni preferencias). */
export function PreviewStep({ values, today }: StepProps) {
  const [open, setOpen] = useState(false);
  const profile = useMemo(() => valuesToPublicProfile(values, today), [values, today]);

  if (!profile) {
    return (
      <View style={styles.wrap} testID="step-preview">
        <AppText variant="body" tone="muted">
          Completa tu nombre y tu fecha de nacimiento para ver la vista previa.
        </AppText>
      </View>
    );
  }
  return (
    <View style={styles.wrap} testID="step-preview">
      <AppText variant="body" tone="muted">
        Así te verán otras personas en cupii
      </AppText>
      <Card style={styles.card} testID="preview-summary">
        <AppText variant="h2" testID="preview-name">
          {`${profile.displayName}, ${profile.age}`}
        </AppText>
        {profile.city ? (
          <AppText variant="caption" tone="muted">
            {profile.city}
          </AppText>
        ) : null}
        {profile.occupation ? <AppText variant="body">{profile.occupation}</AppText> : null}
        {profile.bio ? <AppText variant="body">{profile.bio}</AppText> : null}
        {profile.relationshipIntent ? (
          <AppText variant="bodyStrong">{intentLabel(profile.relationshipIntent)}</AppText>
        ) : null}
        {profile.interests.length > 0 ? (
          <View style={styles.chips}>
            {profile.interests.map((label) => (
              <Chip key={label} label={label} size="sm" />
            ))}
          </View>
        ) : null}
        {profile.prompts.map((p) => (
          <View key={p.id} style={styles.prompt}>
            <AppText variant="caption" tone="muted">
              {p.question}
            </AppText>
            <AppText variant="body">{p.answer}</AppText>
          </View>
        ))}
        <AppText variant="caption" tone="muted">
          {`${profile.photos.length} ${profile.photos.length === 1 ? 'foto' : 'fotos'}`}
        </AppText>
      </Card>
      <Button
        label="Ver perfil completo"
        variant="secondary"
        icon="eye-outline"
        onPress={() => setOpen(true)}
        testID="preview-open"
      />
      <ProfileDetailSheet
        profile={profile}
        visible={open}
        onClose={() => setOpen(false)}
        context="Vista previa · así te ven"
      />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.lg },
  card: { gap: spacing.sm },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs + 2 },
  prompt: { gap: spacing.xxs },
});
