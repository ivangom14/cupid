import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, LoadingState } from '@/components';
import { spacing } from '@/design';
import {
  LEVELS,
  LEVEL_COUNT,
  MESSAGES,
  REQUIREMENT_LABEL,
  requirementDetail,
} from '@/domain/reputation';
import { activeCountLabel } from '@/domain/rewards';
import { useRewards, useRewardsRepository } from '@/features/rewards/hooks';

import { useBadges, useMyReputation, useReputationRepository } from './hooks';
import { BadgeTags, ProgressBar } from './parts';
import { isCupidRoleError } from './ReputationPage';

/**
 * «Mi reputación» en Perfil (cuentas con Cupido): nivel, avance, insignias recientes y próximo
 * objetivo. Discreta: sin cifras de puntuación, sin comparaciones y sin presión por recomendar más.
 */
export function ReputationCard() {
  const router = useRouter();
  const repo = useReputationRepository();
  const query = useMyReputation();
  const badges = useBadges((query.data?.recentBadges.length ?? 0) > 0);
  const rewardsRepo = useRewardsRepository();
  const rewards = useRewards(query.data !== undefined);
  if (!repo || isCupidRoleError(query.error)) return null;
  if (query.isPending) return <LoadingState label="Cargando tu reputación…" />;
  if (!query.data) {
    return (
      <View style={styles.box} accessibilityRole="alert" testID="reputation-error">
        <AppText tone="muted">No hemos podido cargar tu reputación.</AppText>
        <Button
          label="Cargar reputación"
          variant="secondary"
          icon="refresh"
          onPress={() => void query.refetch()}
        />
      </View>
    );
  }
  const r = query.data;
  const next = r.progress.nextLevel;
  const pending = r.progress.requirements.find((q) => !q.met);
  const met = r.progress.requirements.filter((q) => q.met).length;
  const goal =
    next === null
      ? 'Has llegado al nivel más alto.'
      : pending
        ? `Próximo objetivo: ${REQUIREMENT_LABEL[pending.id]} (${requirementDetail(pending)})`
        : 'Cumples los requisitos del siguiente nivel.';
  return (
    <Card style={styles.box} testID="reputation-card">
      <View style={styles.head}>
        <AppText variant="overline" tone="subtle">
          Mi reputación · Nivel {r.level} de {LEVEL_COUNT}
        </AppText>
        <AppText variant="h2" testID="reputation-level">
          {LEVELS[r.level].name}
        </AppText>
      </View>
      <ProgressBar
        fraction={r.progress.fraction}
        label="Avance hacia el siguiente nivel"
        valueText={
          next === null
            ? 'Nivel más alto'
            : `${met} de ${r.progress.requirements.length} requisitos cumplidos`
        }
      />
      <AppText variant="bodyStrong" testID="reputation-message">
        {MESSAGES[r.paused ? 'paused' : r.message]}
      </AppText>
      {r.paused ? null : (
        <AppText variant="caption" tone="muted" testID="reputation-goal">
          {goal}
        </AppText>
      )}
      <BadgeTags ids={r.recentBadges.slice(0, 3).map((b) => b.id)} catalog={badges.data?.items} />
      <View style={styles.actions}>
        <Button
          label="Mi reputación"
          variant="soft"
          onPress={() => router.push('/reputation')}
          testID="open-reputation"
        />
        <Button
          label="Insignias"
          variant="ghost"
          onPress={() => router.push('/reputation/badges')}
          testID="open-badges"
        />
        <Button
          label="Clasificación"
          variant="ghost"
          onPress={() => router.push('/reputation/ranking')}
          testID="open-ranking"
        />
        {rewardsRepo ? (
          <Button
            label={
              rewards.data && rewards.data.activeCount > 0
                ? `Recompensas (${rewards.data.activeCount})`
                : 'Recompensas'
            }
            accessibilityLabel={
              rewards.data && rewards.data.activeCount > 0
                ? `Recompensas, ${activeCountLabel(rewards.data.activeCount)}`
                : 'Recompensas'
            }
            variant="ghost"
            onPress={() => router.push('/rewards')}
            testID="open-rewards"
          />
        ) : null}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  box: { gap: spacing.md },
  head: { gap: spacing.xxs },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
