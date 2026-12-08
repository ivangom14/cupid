import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, FieldErrorText, Icon } from '@/components';
import { pressFeedback, type PressState } from '@/components/interaction';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import type { RelationshipIntent } from '@/domain';
import { PROFILE_CATALOG } from '@/domain/profile';

import { fieldMessage } from '../formModel';
import type { StepProps } from './types';

export function IntentStep({ values, onChange, errors }: StepProps) {
  return (
    <View style={styles.wrap} testID="step-intent">
      <AppText variant="body" tone="muted">
        Elige lo que mejor te describe ahora. Puedes cambiarlo cuando quieras.
      </AppText>
      <View style={styles.list} accessibilityRole="radiogroup" accessibilityLabel="Qué buscas">
        {PROFILE_CATALOG.intents.map((intent) => {
          const selected = values.intent === intent.id;
          return (
            <Pressable
              key={intent.id}
              accessibilityRole="radio"
              accessibilityLabel={intent.label}
              accessibilityHint={intent.description}
              accessibilityState={{ selected, checked: selected }}
              onPress={() => onChange({ intent: intent.id as RelationshipIntent })}
              testID={`intent-${intent.id}`}
              style={(state: PressState) => [
                styles.card,
                selected && styles.selected,
                pressFeedback(state, 0.985),
              ]}
            >
              <View style={styles.text}>
                <AppText variant="bodyStrong" tone={selected ? 'primary' : 'default'}>
                  {intent.label}
                </AppText>
                <AppText variant="caption" tone="muted">
                  {intent.description}
                </AppText>
              </View>
              {selected ? <Icon name="checkmark-circle" size={22} color={colors.primary} /> : null}
            </Pressable>
          );
        })}
      </View>
      <FieldErrorText message={fieldMessage(errors, 'intent')} testID="intent-error" />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.lg },
  list: { gap: spacing.sm },
  card: {
    minHeight: MIN_TOUCH + 12,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1.5,
    borderColor: colors.border,
    padding: spacing.md,
  },
  selected: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  text: { flex: 1, gap: 2 },
});
