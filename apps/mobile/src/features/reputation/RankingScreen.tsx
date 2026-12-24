import { useRouter } from 'expo-router';
import { FlatList, Pressable, RefreshControl, StyleSheet, View } from 'react-native';

import { AppText, Button, Card, EmptyState, ErrorState, LoadingState } from '@/components';
import { colors, MIN_TOUCH, spacing } from '@/design';
import {
  deltaLabel,
  LEVELS,
  ReputationError,
  TIER_LABEL,
  type BadgeView,
  type RankingEntry,
} from '@/domain/reputation';
import { pressFeedback } from '@/components/interaction';
import { useFocusVisible } from '@/platform';

import { useBadges, useRanking, useReputationRepository } from './hooks';
import { BadgeTags, Monogram } from './parts';
import { AccountsOnly, CupidRoleNeeded, isCupidRoleError, ReputationPage } from './ReputationPage';

const PODIUM = 3;

function Row({
  entry,
  catalog,
  onOpen,
}: {
  entry: RankingEntry;
  catalog: BadgeView[] | undefined;
  onOpen: () => void;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  const top = entry.position <= PODIUM;
  const delta = deltaLabel(entry.positionDelta);
  const name = entry.isMe ? `${entry.firstName} (tú)` : entry.firstName;
  const meta = [LEVELS[entry.level].name, `Sello: ${TIER_LABEL[entry.tier]}`].join(' · ');
  const extra = entry.isNew ? 'Nuevo en la clasificación' : delta;
  const badgeNames = entry.featuredBadges.flatMap(
    (id) => catalog?.find((b) => b.id === id)?.name ?? [],
  );
  const label = [
    `Posición ${entry.position}: ${name}`,
    meta,
    extra,
    badgeNames.length > 0 ? `Insignias: ${badgeNames.join(', ')}` : null,
  ]
    .filter(Boolean)
    .join(', ');
  const content = (
    <View style={styles.row}>
      <AppText variant="title" tone="primary" style={styles.position}>
        {entry.position}
      </AppText>
      <Monogram name={entry.firstName} />
      <View style={styles.flex}>
        <AppText variant="bodyStrong">{name}</AppText>
        <AppText variant="caption" tone="muted">
          {meta}
        </AppText>
        {extra ? (
          <AppText variant="caption" tone="subtle">
            {extra}
          </AppText>
        ) : null}
        <BadgeTags ids={entry.featuredBadges} catalog={catalog} />
      </View>
    </View>
  );
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onOpen}
      testID={`ranking-entry-${entry.handle}`}
      {...focusProps}
      style={(state) => [styles.pressable, pressFeedback(state, undefined, focusVisible)]}
    >
      {top ? (
        <Card style={styles.podium} testID={`ranking-top-${entry.handle}`}>
          {content}
        </Card>
      ) : (
        content
      )}
    </Pressable>
  );
}

/** `/reputation/ranking`: clasificación por calidad, paginada y con la posición propia fija. */
export function RankingScreen() {
  const router = useRouter();
  const repo = useReputationRepository();
  const query = useRanking();
  const badges = useBadges(repo !== undefined);
  const pages = query.data?.pages ?? [];
  const first = pages[0];
  const items = [...new Map(pages.flatMap((p) => p.items).map((e) => [e.handle, e])).values()];
  const me = first?.available ? first.me : null;
  const open = (handle: string) => router.push(`/reputation/cupid/${handle}`);
  const refresh = () => void query.refetch();

  let body;
  if (!repo) body = <AccountsOnly />;
  else if (isCupidRoleError(query.error)) body = <CupidRoleNeeded />;
  else if (query.isPending) body = <LoadingState label="Cargando la clasificación…" />;
  else if (!first) {
    body = <ErrorState message="No hemos podido cargar la clasificación." onRetry={refresh} />;
  } else {
    const cursorLost =
      query.error instanceof ReputationError && query.error.code === 'invalid_cursor';
    body = (
      <FlatList
        testID="ranking-list"
        style={styles.flex}
        contentContainerStyle={styles.list}
        data={first.available ? items : []}
        keyExtractor={(e) => e.handle}
        renderItem={({ item }) => (
          <Row entry={item} catalog={badges.data?.items} onOpen={() => open(item.handle)} />
        )}
        refreshControl={
          <RefreshControl
            refreshing={query.isRefetching && !query.isFetchingNextPage}
            onRefresh={refresh}
            tintColor={colors.primary}
          />
        }
        ListHeaderComponent={
          <View style={styles.listHeader}>
            <AppText tone="muted">
              Ordenada por calidad, no por cantidad de recomendaciones.
            </AppText>
            <Button label="Actualizar" variant="ghost" icon="refresh" onPress={refresh} />
          </View>
        }
        ListEmptyComponent={
          <EmptyState
            title="Aún no hay suficientes Cupidos para una clasificación justa"
            message="Vuelve más adelante."
          />
        }
        ListFooterComponent={
          query.isFetchNextPageError ? (
            <View accessibilityRole="alert" testID="ranking-more-error" style={styles.more}>
              <AppText tone="muted">No hemos podido cargar más.</AppText>
              <Button
                label="Reintentar"
                variant="secondary"
                onPress={() => (cursorLost ? refresh() : void query.fetchNextPage())}
              />
            </View>
          ) : query.hasNextPage && first.available ? (
            <Button
              label="Ver más"
              variant="soft"
              loading={query.isFetchingNextPage}
              onPress={() => void query.fetchNextPage()}
              testID="ranking-more"
            />
          ) : undefined
        }
      />
    );
  }

  return (
    <ReputationPage
      title="Clasificación"
      testID="ranking-screen"
      scroll={!first}
      footer={
        me ? (
          <View style={styles.mine} testID="ranking-me">
            <AppText variant="bodyStrong">
              Tu posición: {me.position} de {first?.total}
            </AppText>
            <Button
              label="Ver cómo me ven"
              variant="secondary"
              onPress={() => open(me.handle)}
              testID="ranking-me-open"
            />
          </View>
        ) : undefined
      }
    >
      {body}
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  list: { gap: spacing.sm, paddingBottom: spacing.xl },
  listHeader: { gap: spacing.xs, alignItems: 'flex-start' },
  pressable: { minHeight: MIN_TOUCH },
  podium: { borderColor: colors.primaryLine },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: spacing.sm,
  },
  position: { minWidth: spacing.xxl, textAlign: 'center' },
  more: { gap: spacing.sm },
  mine: { gap: spacing.sm },
});
