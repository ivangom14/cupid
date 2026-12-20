import { useState } from 'react';
import { Platform, StyleSheet, TextInput, View } from 'react-native';

import { AppText, Button } from '@/components';
import { colors, MIN_TOUCH, radii, spacing, typography } from '@/design';
import { canSend, MESSAGE_COUNTER_THRESHOLD, MESSAGE_MAX_CHARS } from '@/domain/chat';

/** Tamaño mínimo (px CSS) de los campos de texto en web: evita el zoom de Safari al enfocar. */
const WEB_FIELD_FONT_SIZE = 16;

/**
 * Compositor: campo multilínea (texto plano) y botón «Enviar» (deshabilitado si está vacío o se pasa
 * del límite). El contador solo aparece cuando falta poco para el máximo.
 */
export function Composer({ onSend }: { onSend: (text: string) => void }) {
  const [text, setText] = useState('');
  const [focused, setFocused] = useState(false);
  const remaining = MESSAGE_MAX_CHARS - text.length;
  const over = remaining < 0;
  const submit = () => {
    if (!canSend(text)) return;
    onSend(text.trim());
    setText('');
  };
  return (
    <View style={styles.wrap}>
      <View style={styles.row}>
        <TextInput
          multiline
          value={text}
          onChangeText={setText}
          placeholder="Escribe un mensaje"
          placeholderTextColor={colors.inkSubtle}
          accessibilityLabel="Escribe un mensaje"
          // Texto plano: sin enlaces, sugerencias ni formato.
          autoCapitalize="sentences"
          dataDetectorTypes="none"
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          style={[styles.input, focused && styles.inputFocused, over && styles.inputOver]}
          testID="chat-input"
        />
        <Button
          label="Enviar"
          accessibilityLabel="Enviar mensaje"
          onPress={submit}
          disabled={!canSend(text)}
          testID="chat-send"
        />
      </View>
      {remaining <= MESSAGE_COUNTER_THRESHOLD ? (
        <AppText
          variant="caption"
          tone={over ? 'accent' : 'muted'}
          accessibilityLiveRegion="polite"
          testID="chat-counter"
        >
          {over
            ? `Mensaje demasiado largo: ${text.length}/${MESSAGE_MAX_CHARS}`
            : `${text.length}/${MESSAGE_MAX_CHARS}`}
        </AppText>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs },
  row: { flexDirection: 'row', alignItems: 'flex-end', gap: spacing.sm },
  input: {
    ...typography.body,
    flex: 1,
    minHeight: MIN_TOUCH + 4,
    maxHeight: MIN_TOUCH * 3,
    color: colors.ink,
    backgroundColor: colors.surface,
    borderRadius: radii.md,
    borderWidth: 1.5,
    borderColor: colors.border,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    ...Platform.select({ web: { fontSize: WEB_FIELD_FONT_SIZE, outlineWidth: 0 } }),
  },
  inputFocused: { borderColor: colors.primary },
  inputOver: { borderColor: colors.danger },
});
