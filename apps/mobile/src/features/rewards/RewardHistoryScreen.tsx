import { useRouter } from 'expo-router';
import { FlatList, Pressable, StyleSheet, View } from 'react-native';

import { AppText, Button, Card, EmptyState, ErrorState, LoadingState } from '@/components';
import { pressFeedback } from '@/components/interaction';
import { MIN_TOUCH, spacing } from '@/design';
import { ReputationError } from '@/domain/reputation';
import {
  grantDates,
  occurrenceText,
  REVOKE_LABEL,
  STATE_LABEL,
  type RewardGrantView,
} from '@/domain/rewards';
import {
  CupidRoleNeeded,
  isCupidRoleError,
  ReputationPage,
} from '@/features/reputation/ReputationPage';
import { useFocusVisible } from '@/platform';

import { useRewardHistory, useRewards, useRewardsRepository } from './hooks';
import { loadMessage, RewardsAccountsOnly } from './shared';

function Row({
  grant,
  name,
  onPress,
}: {
  grant: RewardGrantView;
  name: string;
  onPress: () => void;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  const lines = [
    STATE_LABEL[grant.state],
    occurrenceText(grant.occurrence),
    ...grantDates(grant),
    grant.revokeReason ? REVOKE_LABEL[grant.revokeReason] : null,
  ].filter((l): l is string => l !== null);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={[name, ...lines].join(', ')}
      onPress={onPress}
      testID={`history-${grant.id}`}
      {...focusProps}
      style={(state) => [styles.pressable, pressFeedback(state, undefined, focusVisible)]}
    >
      <Card style={styles.row}>
        <AppText variant="bodyStrong">{name}</AppText>
        {lines.map((line) => (
          <AppText key={line} variant="caption" tone="muted">
            {line}
          </AppText>
        ))}
      </Card>
    </Pressable>
  );
}

/** `/rewards/history`: todas mis concesiones, de la más reciente a la más antigua (por cursor). */
export function RewardHistoryScreen() {
  const router = useRouter();
  const repo = useRewardsRepository();
  const query = useRewardHistory();
  const overview = useRewards();
  const pages = query.data?.pages ?? [];
  const items = [...new Map(pages.flatMap((p) => p.items).map((g) => [g.id, g])).values()];
  const nameOf = (id: string) =>
    overview.data?.items.find((r) => r.id === id)?.name ?? 'Recompensa';

  let body;
  if (!repo) body = <RewardsAccountsOnly />;
  else if (isCupidRoleError(query.error)) body = <CupidRoleNeeded />;
  else if (query.isPending) body = <LoadingState label="Cargando el historial…" />;
  else if (!query.data) {
    body = (
      <ErrorState
        message={loadMessage(query.error, 'No hemos podido cargar el historial.')}
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    const cursorLost =
      query.error instanceof ReputationError && query.error.code === 'invalid_cursor';
    body = (
      <FlatList
        testID="reward-history-list"
        style={styles.flex}
        contentContainerStyle={styles.list}
        data={items}
        keyExtractor={(g) => g.id}
        renderItem={({ item }) => (
          <Row
            grant={item}
            name={nameOf(item.rewardId)}
            onPress={() => router.push(`/rewards/${item.rewardId}`)}
          />
        )}
        ListEmptyComponent={
          <EmptyState
            title="Todavía no hay historial"
            message="Aquí verás las recompensas que vayas consiguiendo."
          />
        }
        ListFooterComponent={
          query.isFetchNextPageError ? (
            <View accessibilityRole="alert" testID="history-more-error" style={styles.more}>
              <AppText tone="muted">No hemos podido cargar más.</AppText>
              <Button
                label="Reintentar"
                variant="secondary"
                onPress={() => (cursorLost ? void query.refetch() : void query.fetchNextPage())}
              />
            </View>
          ) : query.hasNextPage ? (
            <Button
              label="Ver más"
              variant="soft"
              loading={query.isFetchingNextPage}
              onPress={() => void query.fetchNextPage()}
              testID="history-more"
            />
          ) : undefined
        }
      />
    );
  }
  return (
    <ReputationPage title="Historial" testID="reward-history-screen" scroll={!query.data}>
      {body}
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  list: { gap: spacing.sm, paddingBottom: spacing.xl },
  pressable: { minHeight: MIN_TOUCH },
  row: { gap: spacing.xxs },
  more: { gap: spacing.sm },
});
