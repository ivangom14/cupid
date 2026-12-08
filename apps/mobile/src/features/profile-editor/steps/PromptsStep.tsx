import { StyleSheet, View } from 'react-native';

import { AppText, Button, FieldErrorText, TextField } from '@/components';
import { spacing } from '@/design';
import { PROFILE_CATALOG, PROFILE_LIMITS as L, promptLabel, type PromptId } from '@/domain/profile';

import { fieldMessage } from '../formModel';
import type { StepProps } from './types';

export function PromptsStep({ values, onChange, errors }: StepProps) {
  const { prompts } = values;
  const chosen = new Set(prompts.map((p) => p.questionId));
  const full = prompts.length >= L.promptsMax;

  const setAnswer = (index: number, answer: string) =>
    onChange({ prompts: prompts.map((p, i) => (i === index ? { ...p, answer } : p)) });
  const remove = (index: number) => onChange({ prompts: prompts.filter((_, i) => i !== index) });
  const add = (questionId: PromptId) =>
    onChange({ prompts: [...prompts, { questionId, answer: '' }] });

  return (
    <View style={styles.wrap} testID="step-prompts">
      <AppText variant="body" tone="muted">
        {`Responde hasta ${L.promptsMax} preguntas. Son opcionales, pero ayudan a empezar conversaciones.`}
      </AppText>

      {prompts.map((prompt, index) => (
        <View key={prompt.questionId} style={styles.item} testID={`prompt-${prompt.questionId}`}>
          <TextField
            label={promptLabel(prompt.questionId)}
            value={prompt.answer}
            onChangeText={(answer) => setAnswer(index, answer)}
            maxLength={L.promptAnswerMax}
            multiline
            error={fieldMessage(errors, `prompts[${index}]`)}
            testID={`prompt-answer-${prompt.questionId}`}
          />
          <Button
            label="Quitar pregunta"
            variant="ghost"
            icon="trash-outline"
            accessibilityLabel={`Quitar la pregunta ${promptLabel(prompt.questionId)}`}
            onPress={() => remove(index)}
            testID={`prompt-remove-${prompt.questionId}`}
          />
        </View>
      ))}

      <FieldErrorText message={fieldMessage(errors, 'prompts')} />

      {full ? (
        <AppText variant="caption" tone="muted" testID="prompts-full">
          {`Has elegido ${L.promptsMax} preguntas. Quita una para elegir otra.`}
        </AppText>
      ) : (
        <View style={styles.list}>
          <AppText variant="label">Elige una pregunta</AppText>
          {PROFILE_CATALOG.prompts
            .filter((p) => !chosen.has(p.id))
            .map((p) => (
              <Button
                key={p.id}
                label={p.label}
                variant="secondary"
                onPress={() => add(p.id)}
                testID={`prompt-add-${p.id}`}
              />
            ))}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.lg },
  item: { gap: spacing.xs },
  list: { gap: spacing.sm },
});
