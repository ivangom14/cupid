import { Pressable, StyleSheet, View } from 'react-native';

import { AppText } from '@/components';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';

import { clockTime } from './time';

export interface BubbleProps {
  id: string;
  body: string;
  createdAt: string;
  mine: boolean;
  /** Estado del propio mensaje («Enviando…», «Enviado», «Leído», «No se ha enviado · Reintentar»). */
  status?: { text: string; failed: boolean } | null;
  onRetry?: () => void;
  onDiscard?: () => void;
  /** Mantener pulsado (o acción de accesibilidad) un mensaje RECIBIDO: denunciar ese mensaje. */
  onReport?: () => void;
  senderName: string;
}

/** Burbuja: propias a la derecha en violeta, recibidas a la izquierda en superficie clara. Texto plano. */
export function MessageBubble({
  id,
  body,
  createdAt,
  mine,
  status,
  onRetry,
  onDiscard,
  onReport,
  senderName,
}: BubbleProps) {
  const time = clockTime(createdAt);
  const content = (
    <View style={[styles.bubble, mine ? styles.mine : styles.theirs]}>
      <AppText tone={mine ? 'onPrimary' : 'default'} selectable testID={`message-text-${id}`}>
        {body}
      </AppText>
    </View>
  );
  return (
    <View
      style={[styles.line, mine ? styles.lineMine : styles.lineTheirs]}
      testID={`message-${id}`}
    >
      {onReport && !mine ? (
        <Pressable
          onLongPress={onReport}
          delayLongPress={450}
          accessibilityLabel={`${senderName}: ${body}. ${time}`}
          accessibilityHint="Mantén pulsado para denunciar este mensaje"
          accessibilityActions={[{ name: 'report', label: 'Denunciar este mensaje' }]}
          onAccessibilityAction={(e) => {
            if (e.nativeEvent.actionName === 'report') onReport();
          }}
          testID={`message-press-${id}`}
        >
          {content}
        </Pressable>
      ) : (
        content
      )}
      <View style={[styles.meta, mine ? styles.metaMine : null]}>
        {time ? (
          <AppText variant="caption" tone="subtle">
            {time}
          </AppText>
        ) : null}
        {status ? (
          status.failed ? (
            <View style={styles.failed}>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="No se ha enviado. Reintentar"
                onPress={onRetry}
                style={styles.action}
                testID={`message-retry-${id}`}
              >
                <AppText variant="caption" tone="accent">
                  {status.text}
                </AppText>
              </Pressable>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Descartar mensaje"
                onPress={onDiscard}
                style={styles.action}
                testID={`message-discard-${id}`}
              >
                <AppText variant="caption" tone="muted">
                  Descartar
                </AppText>
              </Pressable>
            </View>
          ) : (
            <AppText variant="caption" tone="muted" testID={`message-status-${id}`}>
              {status.text}
            </AppText>
          )
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  line: { maxWidth: '82%', gap: spacing.xxs },
  lineMine: { alignSelf: 'flex-end', alignItems: 'flex-end' },
  lineTheirs: { alignSelf: 'flex-start', alignItems: 'flex-start' },
  bubble: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radii.md,
  },
  mine: { backgroundColor: colors.primary, borderBottomRightRadius: radii.xs },
  theirs: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderBottomLeftRadius: radii.xs,
  },
  meta: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, flexWrap: 'wrap' },
  metaMine: { justifyContent: 'flex-end' },
  failed: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  action: { minHeight: MIN_TOUCH, justifyContent: 'center' },
});
