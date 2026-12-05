import { useCallback, useEffect, useState } from 'react';
import { Animated, Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import {
  Button,
  Card,
  Chip,
  EmptyState,
  ErrorState,
  LoadingState,
  ProfileCard,
  Screen,
  SimulatedBadge,
} from '@/components';
import { colors, MIN_TOUCH, radii, spacing, typography } from '@/design';
import type { AffinityReason, CandidatePair, EvaluationVerdict } from '@/domain';
import { useSession } from '@/session/SessionProvider';

import { usePairs, useSubmitEvaluation } from './hooks';
import { REASON_LABELS, REASON_ORDER, VERDICTS } from './reasons';

export function CupidScreen() {
  const pairsQuery = usePairs();
  const submit = useSubmitEvaluation();
  const { evaluationsThisSession, recordEvaluation } = useSession();
  const [index, setIndex] = useState(0);
  const [reasons, setReasons] = useState<AffinityReason[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [anim] = useState(() => new Animated.Value(1));

  const { data, hasNextPage, isFetchingNextPage, fetchNextPage } = pairsQuery;
  const pairs: CandidatePair[] = data?.pages.flatMap((p) => p.items) ?? [];
  const current = pairs[index];

  useEffect(() => {
    if (!current && hasNextPage && !isFetchingNextPage && data) void fetchNextPage();
  }, [current, hasNextPage, isFetchingNextPage, data, fetchNextPage]);

  const advance = useCallback(() => {
    setReasons([]);
    setIndex((i) => i + 1);
    anim.setValue(0);
    Animated.timing(anim, {
      toValue: 1,
      duration: 280,
      useNativeDriver: Platform.OS !== 'web',
    }).start();
  }, [anim]);

  const onVerdict = (verdict: EvaluationVerdict) => {
    if (!current || submit.isPending) return;
    submit.mutate(
      { pairId: current.id, verdict, reasons },
      {
        onSuccess: () => {
          recordEvaluation();
          setFeedback('¡Gracias! Tu opinión ayuda a la comunidad.');
          advance();
        },
      },
    );
  };

  const onSkip = () => {
    setFeedback(null);
    advance();
  };

  const toggleReason = (r: AffinityReason) =>
    setReasons((prev) => (prev.includes(r) ? prev.filter((x) => x !== r) : [...prev, r]));

  const restart = () => {
    setFeedback(null);
    setIndex(0);
  };

  let body;
  if (pairsQuery.isPending || (!current && hasNextPage)) {
    body = <LoadingState label="Buscando parejas para evaluar…" />;
  } else if (pairsQuery.isError) {
    body = <ErrorState onRetry={() => void pairsQuery.refetch()} />;
  } else if (!current) {
    body = (
      <EmptyState
        title="Has evaluado todas las parejas de demostración"
        message="Gracias por participar. Puedes volver a empezar la demo cuando quieras."
        actionLabel="Reiniciar demo"
        onAction={restart}
      />
    );
  } else {
    body = (
      <Animated.View
        style={[
          styles.stack,
          {
            opacity: anim,
            transform: [
              { translateY: anim.interpolate({ inputRange: [0, 1], outputRange: [24, 0] }) },
            ],
          },
        ]}
      >
        <View style={styles.pair}>
          <ProfileCard profile={current.first} testID="profile-first" compact />
          <ProfileCard profile={current.second} testID="profile-second" compact />
        </View>
        <Card style={styles.common}>
          <Text style={styles.h2}>Lo que tienen en común</Text>
          <View style={styles.row}>
            {current.sharedInterests.map((i) => (
              <Chip key={i} label={i} tone="lime" />
            ))}
          </View>
          {current.affinityHints.map((h) => (
            <Text key={h} style={styles.hint}>
              • {h}
            </Text>
          ))}
        </Card>
        <Card style={styles.common}>
          <Text style={styles.h1} accessibilityRole="header">
            ¿Crees que encajan?
          </Text>
          <Text style={styles.note}>
            Valora la afinidad entre sus personalidades, intereses y proyectos de vida. No se trata
            del aspecto físico.
          </Text>
          <Text style={styles.label}>¿Por qué? (opcional)</Text>
          <View style={styles.row}>
            {REASON_ORDER.map((r) => (
              <Chip
                key={r}
                label={REASON_LABELS[r]}
                selected={reasons.includes(r)}
                onPress={() => toggleReason(r)}
              />
            ))}
          </View>
          <View style={styles.verdicts}>
            {VERDICTS.map((v) => (
              <Pressable
                key={v.verdict}
                accessibilityRole="button"
                accessibilityLabel={v.label}
                accessibilityState={{ disabled: submit.isPending }}
                disabled={submit.isPending}
                onPress={() => onVerdict(v.verdict)}
                style={[
                  styles.verdict,
                  { backgroundColor: v.colors.bg, borderColor: v.colors.solid },
                ]}
              >
                <Text style={[styles.verdictText, { color: v.colors.fg }]}>{v.label}</Text>
              </Pressable>
            ))}
          </View>
          {submit.isError ? (
            <Text style={styles.error} accessibilityRole="alert">
              No se pudo guardar tu evaluación. Inténtalo de nuevo.
            </Text>
          ) : null}
          <Button label="Saltar" variant="ghost" onPress={onSkip} />
        </Card>
      </Animated.View>
    );
  }

  return (
    <Screen>
      <View style={styles.header}>
        <Text style={styles.title} accessibilityRole="header">
          Cupido
        </Text>
        <SimulatedBadge />
      </View>
      <Text style={styles.counter} testID="session-counter">
        Evaluaciones en esta sesión: {evaluationsThisSession}
      </Text>
      {feedback ? (
        <View style={styles.feedback} accessibilityLiveRegion="polite">
          <Text style={styles.feedbackText}>{feedback}</Text>
        </View>
      ) : null}
      {body}
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { gap: spacing.sm },
  title: { ...typography.h1, color: colors.ink },
  counter: { ...typography.label, color: colors.inkMuted },
  stack: { gap: spacing.lg },
  pair: { flexDirection: 'row', gap: spacing.sm, alignItems: 'stretch' },
  common: { gap: spacing.md },
  h1: { ...typography.h1, color: colors.ink },
  h2: { ...typography.h2, color: colors.ink },
  note: { ...typography.body, color: colors.inkMuted },
  label: { ...typography.label, color: colors.ink },
  hint: { ...typography.body, color: colors.ink },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  verdicts: { gap: spacing.sm },
  verdict: {
    minHeight: MIN_TOUCH + 8,
    borderRadius: radii.md,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.lg,
  },
  verdictText: { ...typography.label, fontSize: 16 },
  error: { ...typography.body, color: colors.danger },
  feedback: {
    backgroundColor: colors.lime,
    borderRadius: radii.md,
    padding: spacing.md,
  },
  feedbackText: { ...typography.label, color: colors.ink },
});
