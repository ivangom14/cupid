import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Card, Icon } from '@/components';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import { ReputationError, type Feedback } from '@/domain/reputation';
import { pressFeedback } from '@/components/interaction';
import { useFocusVisible } from '@/platform';

import { useRecommendationFeedback, useReputationRepository, useSendFeedback } from './hooks';

const OPTIONS: { value: Feedback; label: string }[] = [
  { value: 'positive', label: 'Sí, tenía sentido' },
  { value: 'negative', label: 'No mucho' },
];

/** La conexión ya no existe o no está accesible: la pregunta se oculta sin explicar nada. */
const unavailable = (error: unknown) =>
  error instanceof ReputationError &&
  (error.code === 'match_not_found' || error.code === 'match_unavailable');

function Option({
  label,
  checked,
  disabled,
  onPress,
  testID,
}: {
  label: string;
  checked: boolean;
  disabled: boolean;
  onPress: () => void;
  testID: string;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityLabel={label}
      aria-checked={checked}
      aria-disabled={disabled}
      disabled={disabled}
      onPress={onPress}
      testID={testID}
      {...focusProps}
      style={(state) => [
        styles.option,
        checked && styles.checked,
        pressFeedback(state, undefined, focusVisible),
      ]}
    >
      <Icon
        name={checked ? 'checkmark-circle' : 'help-circle-outline'}
        size={20}
        color={checked ? colors.primaryInk : colors.inkSubtle}
      />
      <AppText variant="bodyStrong">{label}</AppText>
    </Pressable>
  );
}

/**
 * Valoración privada de la recomendación que originó la conexión (una por persona, editable). No se
 * le cuenta a nadie ni afecta a la otra persona. Oculta si no se puede cargar (404/410/403).
 */
export function RecommendationFeedback({ matchId }: { matchId: string }) {
  const repo = useReputationRepository();
  const query = useRecommendationFeedback(matchId);
  const send = useSendFeedback(matchId);
  if (!repo || !query.data || unavailable(query.error) || unavailable(send.error)) return null;
  const value = send.isPending ? send.variables : query.data.value;
  const limited = send.error instanceof ReputationError && send.error.code === 'rate_limited';
  return (
    <Card style={styles.box} testID="recommendation-feedback">
      <AppText variant="bodyStrong" accessibilityRole="header">
        ¿Te pareció una buena recomendación?
      </AppText>
      <View style={styles.options} accessibilityRole="radiogroup">
        {OPTIONS.map((o) => (
          <Option
            key={o.value}
            label={o.label}
            checked={value === o.value}
            disabled={send.isPending}
            onPress={() => {
              if (value !== o.value) send.mutate(o.value);
            }}
            testID={`feedback-${o.value}`}
          />
        ))}
      </View>
      <AppText variant="caption" tone="muted">
        Es privado: no se lo contamos a nadie y no afecta a la otra persona.
      </AppText>
      {send.isError ? (
        <AppText variant="caption" tone="accent" accessibilityRole="alert" testID="feedback-error">
          {limited
            ? 'Espera un momento antes de cambiar tu respuesta.'
            : 'No se ha podido guardar. Inténtalo de nuevo.'}
        </AppText>
      ) : value ? (
        <AppText variant="caption" tone="muted" accessibilityLiveRegion="polite">
          Guardado. Puedes cambiar tu respuesta cuando quieras.
        </AppText>
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  box: { gap: spacing.sm },
  options: { gap: spacing.sm },
  option: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    minHeight: MIN_TOUCH,
    paddingHorizontal: spacing.md,
    borderRadius: radii.md,
    borderWidth: 1.5,
    borderColor: colors.border,
  },
  checked: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
});
