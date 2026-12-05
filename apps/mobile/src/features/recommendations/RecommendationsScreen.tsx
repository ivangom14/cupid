import { StyleSheet, Text, View } from 'react-native';

import { EmptyState, ErrorState, LoadingState, Screen, SimulatedBadge } from '@/components';
import { colors, spacing, typography } from '@/design';

import { useRecommendations, useRespond } from './hooks';
import { RecommendationCard } from './RecommendationCard';

export function RecommendationsScreen() {
  const query = useRecommendations();
  const respond = useRespond();
  const visible = query.data?.filter((r) => r.status !== 'dismissed') ?? [];

  let body;
  if (query.isPending) body = <LoadingState label="Cargando recomendaciones…" />;
  else if (query.isError) body = <ErrorState onRetry={() => void query.refetch()} />;
  else if (visible.length === 0)
    body = (
      <EmptyState
        title="No tienes recomendaciones pendientes"
        message="Cuando la comunidad proponga nuevas personas, las verás aquí."
      />
    );
  else
    body = visible.map((r) => (
      <RecommendationCard
        key={r.id}
        recommendation={r}
        busy={respond.isPending}
        onRespond={(decision) => respond.mutate({ id: r.id, decision })}
      />
    ));

  return (
    <Screen>
      <View style={styles.header}>
        <Text style={styles.title} accessibilityRole="header">
          Recomendaciones
        </Text>
        <SimulatedBadge />
      </View>
      <Text style={styles.intro}>
        Personas que la comunidad cree que podrían encajar contigo. Tú decides si te interesan.
      </Text>
      {respond.isError ? (
        <Text style={styles.error} accessibilityRole="alert">
          No se pudo guardar tu respuesta. Inténtalo de nuevo.
        </Text>
      ) : null}
      {body}
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { gap: spacing.sm },
  title: { ...typography.h1, color: colors.ink },
  intro: { ...typography.body, color: colors.inkMuted },
  error: { ...typography.body, color: colors.danger },
});
