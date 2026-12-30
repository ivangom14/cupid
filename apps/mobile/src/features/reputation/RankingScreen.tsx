import { useRouter } from 'expo-router';
import { useState } from 'react';
import { FlatList, Pressable, RefreshControl, ScrollView, StyleSheet, View } from 'react-native';

import { AppText, Button, EmptyState, ErrorState, Icon, LoadingState } from '@/components';
import { colors, MIN_TOUCH, radii, spacing, strokes } from '@/design';
import { LEVELS, ReputationError, type BadgeView, type RankingEntry } from '@/domain/reputation';
import { pressFeedback } from '@/components/interaction';
import { DiscoverCupids } from '@/features/rewards/DiscoverCupids';
import { useFocusVisible } from '@/platform';

import { useBadges, useRanking, useReputationRepository } from './hooks';
import { badgeIcon, Monogram } from './parts';
import { AccountsOnly, CupidRoleNeeded, isCupidRoleError, ReputationPage } from './ReputationPage';

export type RankingTab = 'general' | 'discover';
/** Insignias visibles por fila (el resto, en la tarjeta pública). */
const ROW_BADGES = 2;

function Row({
  entry,
  catalog,
  shared,
  onOpen,
}: {
  entry: RankingEntry;
  catalog: BadgeView[] | undefined;
  shared: boolean;
  onOpen: () => void;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  const rise = entry.positionDelta && entry.positionDelta > 0 ? entry.positionDelta : null;
  const name = entry.isMe ? `${entry.firstName} (tú)` : entry.firstName;
  const level = LEVELS[entry.level].name;
  const extra = entry.isNew ? 'Nuevo' : rise ? `Sube ${rise}` : null;
  const shown = entry.featuredBadges.slice(0, ROW_BADGES).flatMap((id) => {
    const b = catalog?.find((x) => x.id === id);
    return b ? [b] : [];
  });
  const label = [
    `Posición ${entry.position}${shared ? ', compartida' : ''}: ${name}`,
    level,
    extra,
    shown.length > 0 ? `Insignias: ${shown.map((b) => b.name).join(', ')}` : null,
  ]
    .filter(Boolean)
    .join(', ');
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onOpen}
      testID={`ranking-entry-${entry.handle}`}
      {...focusProps}
      style={(state) => [
        styles.pressable,
        entry.isMe && styles.mineRow,
        pressFeedback(state, undefined, focusVisible),
      ]}
    >
      <View style={styles.row}>
        <AppText variant="title" tone="primary" style={styles.position}>
          {entry.position}
        </AppText>
        <Monogram name={entry.firstName} level={entry.level} />
        <View style={styles.flex}>
          <AppText variant="bodyStrong" numberOfLines={1}>
            {name}
          </AppText>
          <AppText variant="caption" tone="muted" numberOfLines={1}>
            {level}
            {extra ? ` · ${extra}` : ''}
          </AppText>
        </View>
        <View style={styles.badges} aria-hidden>
          {shown.map((b) => (
            <View key={b.id} style={styles.badge}>
              <Icon name={badgeIcon(b.icon)} size={14} color={colors.onLime} />
            </View>
          ))}
        </View>
      </View>
    </Pressable>
  );
}

function Tabs({ tab, onChange }: { tab: RankingTab; onChange: (t: RankingTab) => void }) {
  const item = (value: RankingTab, label: string) => {
    const selected = tab === value;
    return (
      <Pressable
        accessibilityRole="tab"
        accessibilityLabel={label}
        aria-selected={selected}
        onPress={() => onChange(value)}
        style={[styles.segment, selected && styles.segmentSelected]}
        testID={`ranking-tab-${value}`}
      >
        <AppText variant="label" tone={selected ? 'onNight' : 'muted'}>
          {label}
        </AppText>
      </Pressable>
    );
  };
  return (
    <View style={styles.segmented} accessibilityRole="tablist">
      {item('general', 'General')}
      {item('discover', 'Descubrir')}
    </View>
  );
}

/** «Descubrir»: Cupidos «En temporada» y «Promesas» (recompensas de visibilidad, Fase 11). */
function DiscoverTab() {
  return (
    <ScrollView contentContainerStyle={styles.discover} testID="discover-tab">
      <AppText tone="muted">
        Cupidos con una recompensa de visibilidad activa que han elegido aparecer aquí, por turnos.
        No cambia el orden de la clasificación.
      </AppText>
      <DiscoverCupids
        empty={
          <EmptyState
            title="Ahora no hay Cupidos en Descubrir"
            message="Aparecen por turnos cuando tienen una temporada o una promesa activa."
          />
        }
      />
    </ScrollView>
  );
}

/**
 * `/reputation/ranking` (R3): «General» —clasificación por calidad, paginada, con filas compactas y
 * la posición propia fija— y «Descubrir» —Cupidos «En temporada» y «Promesas»—.
 */
export function RankingScreen({ initialTab = 'general' }: { initialTab?: RankingTab }) {
  const [tab, setTab] = useState<RankingTab>(initialTab);
  const router = useRouter();
  const repo = useReputationRepository();
  const query = useRanking();
  const badges = useBadges(repo !== undefined);
  const pages = query.data?.pages ?? [];
  const first = pages[0];
  const items = [...new Map(pages.flatMap((p) => p.items).map((e) => [e.handle, e])).values()];
  const me = first?.available ? first.me : null;
  const positions = new Map<number, number>();
  items.forEach((e) => positions.set(e.position, (positions.get(e.position) ?? 0) + 1));
  const open = (handle: string) => router.push(`/reputation/cupid/${handle}`);
  const refresh = () => void query.refetch();

  let body;
  if (!repo) body = <AccountsOnly />;
  else if (tab === 'discover') body = <DiscoverTab />;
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
          <Row
            entry={item}
            catalog={badges.data?.items}
            shared={(positions.get(item.position) ?? 0) > 1}
            onOpen={() => open(item.handle)}
          />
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
      scroll={!repo || (tab === 'general' && !first)}
      footer={
        me && tab === 'general' ? (
          <View style={styles.mine} testID="ranking-me">
            <AppText variant="bodyStrong">
              Tu posición: {me.position}.º de {first?.total}
              {(positions.get(me.position) ?? 0) > 1 ? ' (compartida)' : ''}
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
      {repo ? <Tabs tab={tab} onChange={setTab} /> : null}
      {body}
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  list: { gap: spacing.xs, paddingBottom: spacing.xl },
  listHeader: { gap: spacing.xs, alignItems: 'flex-start' },
  pressable: { minHeight: MIN_TOUCH },
  mineRow: {
    backgroundColor: colors.primarySoft,
    borderRadius: radii.md,
    borderWidth: strokes.hair,
    borderColor: colors.primaryLine,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.sm,
  },
  badges: { flexDirection: 'row', gap: spacing.xxs },
  badge: {
    width: spacing.xxl,
    height: spacing.xxl,
    borderRadius: radii.pill,
    backgroundColor: colors.lime,
    borderWidth: strokes.hair,
    borderColor: colors.stroke,
    alignItems: 'center',
    justifyContent: 'center',
  },
  segmented: {
    flexDirection: 'row',
    backgroundColor: colors.backgroundAlt,
    borderRadius: radii.pill,
    padding: spacing.xs,
  },
  segment: {
    flex: 1,
    minHeight: MIN_TOUCH,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: radii.pill,
  },
  segmentSelected: { backgroundColor: colors.night },
  discover: { gap: spacing.md, paddingBottom: spacing.xl },
  position: { minWidth: spacing.xxl, textAlign: 'center' },
  more: { gap: spacing.sm },
  mine: { gap: spacing.sm },
});
