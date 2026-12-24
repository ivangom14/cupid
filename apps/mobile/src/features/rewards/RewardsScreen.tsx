import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, ErrorState, LoadingState } from '@/components';
import { spacing } from '@/design';
import {
  activeCountLabel,
  ON_HOLD_MESSAGE,
  PAUSED_MESSAGE,
  requirementText,
  type RewardsOverview,
  type RewardState,
  type RewardView,
} from '@/domain/rewards';
import { useBadges } from '@/features/reputation/hooks';
import {
  CupidRoleNeeded,
  isCupidRoleError,
  ReputationPage,
} from '@/features/reputation/ReputationPage';

import { useRewards, useRewardsRepository } from './hooks';
import { RewardCard } from './RewardCard';
import { RewardCelebration } from './RewardCelebration';
import { loadMessage, RewardsAccountsOnly } from './shared';
import { SpotlightToggle } from './SpotlightToggle';

const SECTIONS: { id: string; title: string; states: RewardState[] }[] = [
  { id: 'active', title: 'Activas', states: ['active'] },
  { id: 'earned', title: 'Obtenidas', states: ['unlocked', 'inactive', 'paused', 'expired'] },
  { id: 'revoked', title: 'Retiradas', states: ['revoked'] },
  { id: 'pending', title: 'Por conseguir', states: ['available', 'locked'] },
];

function Summary({
  data,
  badgeName,
}: {
  data: RewardsOverview;
  badgeName: (id: string) => string | undefined;
}) {
  const next: RewardView | undefined = data.items.find((r) => r.id === data.nextReward);
  const unmet = next?.requirements.filter((r) => !r.met) ?? [];
  return (
    <Card style={styles.summary} testID="rewards-summary">
      <AppText variant="h2" accessibilityRole="header">
        {activeCountLabel(data.activeCount)}
      </AppText>
      {next && unmet.length > 0 ? (
        <AppText tone="muted" testID="rewards-next">
          Próxima: {next.name}. Te falta:{' '}
          {unmet.map((r) => requirementText(r, badgeName)).join(' y ')}.
        </AppText>
      ) : null}
      {data.unlockedCount === 0 ? (
        <AppText tone="muted" testID="rewards-empty">
          Aún no tienes recompensas. Llegan cuando tus recomendaciones acaban en conexiones de
          calidad y subes de nivel o consigues insignias. No hace falta recomendar más.
        </AppText>
      ) : null}
    </Card>
  );
}

/** `/rewards`: centro de recompensas. */
export function RewardsScreen({ active = true }: { active?: boolean }) {
  const router = useRouter();
  const repo = useRewardsRepository();
  const query = useRewards();
  const badges = useBadges(repo !== undefined);
  const data = query.data;
  const badgeName = (id: string) => badges.data?.items.find((b) => b.id === id)?.name;

  let body;
  if (!repo) body = <RewardsAccountsOnly />;
  else if (isCupidRoleError(query.error)) body = <CupidRoleNeeded />;
  else if (query.isPending) body = <LoadingState label="Cargando tus recompensas…" />;
  else if (!data) {
    body = (
      <ErrorState
        message={loadMessage(query.error, 'No hemos podido cargar tus recompensas.')}
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    body = (
      <>
        {data.paused ? (
          <AppText variant="bodyStrong" accessibilityRole="alert" testID="rewards-paused">
            {PAUSED_MESSAGE}
          </AppText>
        ) : null}
        {data.onHold ? (
          <AppText variant="bodyStrong" accessibilityRole="alert" testID="rewards-on-hold">
            {ON_HOLD_MESSAGE}
          </AppText>
        ) : null}
        <Summary data={data} badgeName={badgeName} />
        {SECTIONS.map((section) => {
          const rewards = data.items.filter((r) => section.states.includes(r.state));
          if (rewards.length === 0) return null;
          return (
            <View key={section.id} style={styles.section} testID={`rewards-${section.id}`}>
              <AppText variant="h2" accessibilityRole="header">
                {section.title}
              </AppText>
              {rewards.map((r) => (
                <RewardCard key={r.id} reward={r} onPress={() => router.push(`/rewards/${r.id}`)} />
              ))}
            </View>
          );
        })}
        <SpotlightToggle status={data.spotlight} />
      </>
    );
  }

  return (
    <ReputationPage
      title="Recompensas"
      testID="rewards-screen"
      footer={
        data ? (
          <Button
            label="Historial"
            variant="secondary"
            onPress={() => router.push('/rewards/history')}
            testID="open-reward-history"
          />
        ) : undefined
      }
    >
      {body}
      <RewardCelebration overview={data} active={active} />
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  summary: { gap: spacing.sm },
  section: { gap: spacing.md },
});
