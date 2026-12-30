import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Card, ErrorState, LoadingState } from '@/components';
import { pressFeedback } from '@/components/interaction';
import { MIN_TOUCH, spacing } from '@/design';
import { LEVELS, type BadgeView } from '@/domain/reputation';
import { MARK_LABEL, SECTION_TITLE, type SpotlightCupid } from '@/domain/rewards';
import { useBadges } from '@/features/reputation/hooks';
import { BadgeTags } from '@/features/reputation/parts';
import { useFocusVisible } from '@/platform';

import { useDiscover, useRewardsRepository } from './hooks';
import { MarkChips, MarkedMonogram } from './parts';

function CupidCard({
  cupid,
  catalog,
  onPress,
}: {
  cupid: SpotlightCupid;
  catalog: BadgeView[] | undefined;
  onPress: () => void;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  const level = LEVELS[cupid.level].name;
  const marks = cupid.recognitions.flatMap((m) =>
    m === 'public_frame' || m === 'public_seal' || m === 'public_ribbon' ? [MARK_LABEL[m]] : [],
  );
  const badgeNames = cupid.featuredBadges.flatMap(
    (id) => catalog?.find((b) => b.id === id)?.name ?? [],
  );
  const label = [
    cupid.firstName,
    level,
    ...marks,
    badgeNames.length > 0 ? `Insignias: ${badgeNames.join(', ')}` : null,
  ]
    .filter(Boolean)
    .join(', ');
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      testID={`discover-${cupid.handle}`}
      {...focusProps}
      style={(state) => [styles.pressable, pressFeedback(state, undefined, focusVisible)]}
    >
      <Card style={styles.card}>
        <MarkedMonogram name={cupid.firstName} marks={cupid.recognitions} level={cupid.level} />
        <View style={styles.flex}>
          <AppText variant="bodyStrong">{cupid.firstName}</AppText>
          <AppText variant="caption" tone="muted">
            {level}
          </AppText>
          <MarkChips marks={cupid.recognitions} />
          <BadgeTags ids={cupid.featuredBadges} catalog={catalog} />
        </View>
      </Card>
    </Pressable>
  );
}

const SECTION_NOTE = {
  featured: 'Con una temporada de visibilidad por su nuevo nivel',
  rising: 'Cupidos nuevos que ya aciertan',
} as const;

/**
 * Secciones de «Descubrir» («En temporada» y «Promesas»), en la pestaña «Descubrir» de la
 * clasificación (R3). Sin nada que mostrar, `empty` (o nada).
 */
export function DiscoverCupids({ empty = null }: { empty?: React.ReactNode }) {
  const router = useRouter();
  const repo = useRewardsRepository();
  const query = useDiscover();
  const badges = useBadges(repo !== undefined);
  const data = query.data;
  const sections = data?.available ? data.sections.filter((s) => s.items.length > 0) : [];
  if (!repo) return null;
  if (query.isPending) return <LoadingState label="Cargando Descubrir…" />;
  if (query.isError && !data) {
    return (
      <ErrorState
        message="No hemos podido cargar Descubrir."
        onRetry={() => void query.refetch()}
      />
    );
  }
  if (sections.length === 0) return <>{empty}</>;
  return (
    <View style={styles.box} testID="discover-cupids">
      {sections.map((section) => (
        <View key={section.id} style={styles.box} testID={`discover-section-${section.id}`}>
          <View>
            <AppText variant="h2" accessibilityRole="header">
              {SECTION_TITLE[section.id]}
            </AppText>
            <AppText variant="caption" tone="muted">
              {SECTION_NOTE[section.id]}
            </AppText>
          </View>
          {section.items.map((cupid) => (
            <CupidCard
              key={cupid.handle}
              cupid={cupid}
              catalog={badges.data?.items}
              onPress={() => router.push(`/reputation/cupid/${cupid.handle}`)}
            />
          ))}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1, gap: spacing.xxs },
  box: { gap: spacing.md },
  pressable: { minHeight: MIN_TOUCH },
  card: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
});
