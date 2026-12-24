import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Card, Chip, EmptyState, ErrorState, LoadingState } from '@/components';
import { spacing } from '@/design';
import { ReputationError } from '@/domain/reputation';
import {
  CATEGORY_LABEL,
  durationText,
  grantDates,
  KIND_LABEL,
  occurrenceText,
  PAUSED_MESSAGE,
  repeatableText,
  requirementText,
  REVOKE_LABEL,
  STATE_LABEL,
  type RewardGrantView,
} from '@/domain/rewards';
import { useBadges } from '@/features/reputation/hooks';
import {
  CupidRoleNeeded,
  isCupidRoleError,
  ReputationPage,
} from '@/features/reputation/ReputationPage';

import { useRewardDetail, useRewardsRepository } from './hooks';
import { ConditionRow, RewardIcon } from './parts';
import { loadMessage, RewardsAccountsOnly } from './shared';

function Grant({ grant, testID }: { grant: RewardGrantView; testID: string }) {
  const by = occurrenceText(grant.occurrence);
  return (
    <Card style={styles.grant} testID={testID}>
      <AppText variant="bodyStrong">{STATE_LABEL[grant.state]}</AppText>
      {by ? <AppText variant="caption">{by}</AppText> : null}
      {grantDates(grant).map((line) => (
        <AppText key={line} variant="caption" tone="muted">
          {line}
        </AppText>
      ))}
      {grant.revokeReason ? (
        <AppText variant="caption" tone="muted">
          {REVOKE_LABEL[grant.revokeReason]}
        </AppText>
      ) : null}
    </Card>
  );
}

/** `/rewards/[rewardId]`: qué es, qué da, cómo se consigue y mis concesiones. */
export function RewardDetailScreen({ rewardId }: { rewardId: string }) {
  const router = useRouter();
  const repo = useRewardsRepository();
  const query = useRewardDetail(rewardId);
  const badges = useBadges(repo !== undefined);
  const data = query.data;
  const badgeName = (id: string) => badges.data?.items.find((b) => b.id === id)?.name;

  let body;
  if (!repo) body = <RewardsAccountsOnly />;
  else if (isCupidRoleError(query.error)) body = <CupidRoleNeeded />;
  else if (query.error instanceof ReputationError && query.error.code === 'reward_not_found') {
    body = (
      <EmptyState
        title="Esta recompensa no existe"
        actionLabel="Ver recompensas"
        onAction={() => router.replace('/rewards')}
      />
    );
  } else if (query.isPending) body = <LoadingState label="Cargando la recompensa…" />;
  else if (!data) {
    body = (
      <ErrorState
        message={loadMessage(query.error, 'No hemos podido cargar esta recompensa.')}
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    const { reward, grants } = data;
    const current = reward.current;
    const previous = grants.filter((g) => g.id !== current?.id);
    body = (
      <>
        <View style={styles.head} testID="reward-detail">
          <RewardIcon icon={reward.icon} />
          <AppText variant="h1" style={styles.center} accessibilityRole="header">
            {reward.name}
          </AppText>
          <View style={styles.chips}>
            <Chip label={CATEGORY_LABEL[reward.category]} size="sm" />
            <Chip label={STATE_LABEL[reward.state]} size="sm" tone="outline" />
          </View>
          <AppText tone="muted" style={styles.center}>
            {reward.description}
          </AppText>
        </View>
        {reward.state === 'paused' ? (
          <AppText accessibilityRole="alert">{PAUSED_MESSAGE}</AppText>
        ) : null}
        <View style={styles.section}>
          <AppText variant="h2" accessibilityRole="header">
            Qué obtienes
          </AppText>
          <AppText>{reward.benefitText}</AppText>
        </View>
        <View style={styles.section}>
          <AppText variant="h2" accessibilityRole="header">
            Cómo se consigue
          </AppText>
          <AppText tone="muted">{reward.howTo}</AppText>
          {reward.requirements.map((r, i) => (
            <ConditionRow key={i} label={requirementText(r, badgeName)} met={r.met} />
          ))}
        </View>
        <View style={styles.section} testID="reward-rules">
          <AppText variant="h2" accessibilityRole="header">
            Condiciones
          </AppText>
          <AppText>Tipo: {KIND_LABEL[reward.kind]}</AppText>
          <AppText>{durationText(reward)}</AppText>
          <AppText>{repeatableText(reward)}</AppText>
          <AppText>No se acumula</AppText>
        </View>
        {current ? (
          <View style={styles.section}>
            <AppText variant="h2" accessibilityRole="header">
              Tu concesión
            </AppText>
            <Grant grant={current} testID="reward-current" />
          </View>
        ) : null}
        {previous.length > 0 ? (
          <View style={styles.section}>
            <AppText variant="h2" accessibilityRole="header">
              Concesiones anteriores
            </AppText>
            {previous.map((g) => (
              <Grant key={g.id} grant={g} testID={`reward-grant-${g.id}`} />
            ))}
          </View>
        ) : null}
      </>
    );
  }
  return (
    <ReputationPage title="Recompensa" testID="reward-detail-screen">
      {body}
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  head: { alignItems: 'center', gap: spacing.sm },
  center: { textAlign: 'center' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.sm },
  section: { gap: spacing.sm },
  grant: { gap: spacing.xxs },
});
