import { StyleSheet, View } from 'react-native';

import { AppText, Card, ErrorState, Icon, LoadingState } from '@/components';
import { colors, spacing } from '@/design';
import { formatDate, type BadgeCategory, type BadgeView } from '@/domain/reputation';

import { useBadges, useReputationRepository } from './hooks';
import { badgeIcon, ProgressBar } from './parts';
import { AccountsOnly, CupidRoleNeeded, isCupidRoleError, ReputationPage } from './ReputationPage';

const CATEGORIES: { id: BadgeCategory; label: string }[] = [
  { id: 'quality', label: 'Calidad' },
  { id: 'consistency', label: 'Constancia' },
  { id: 'experience', label: 'Experiencia' },
];

function BadgeItem({ badge }: { badge: BadgeView }) {
  const state = badge.earned
    ? `Conseguida${badge.earnedAt ? ` el ${formatDate(badge.earnedAt)}` : ''}`
    : 'Pendiente';
  return (
    <Card style={[styles.item, !badge.earned && styles.locked]} testID={`badge-${badge.id}`}>
      <View style={styles.row}>
        <Icon
          name={badge.earned ? badgeIcon(badge.icon) : 'lock-closed-outline'}
          size={24}
          color={badge.earned ? colors.primaryInk : colors.inkSubtle}
        />
        <View style={styles.flex}>
          <AppText variant="bodyStrong">{badge.name}</AppText>
          <AppText variant="caption" tone="muted">
            {state}
          </AppText>
        </View>
      </View>
      <AppText variant="caption" tone="muted">
        {badge.earned ? badge.description : badge.howTo}
      </AppText>
      {!badge.earned && typeof badge.progress === 'number' ? (
        <ProgressBar fraction={badge.progress} label={`Avance de ${badge.name}`} />
      ) : null}
    </Card>
  );
}

/** `/reputation/badges`: catálogo por categoría, conseguidas con fecha y pendientes con cómo. */
export function BadgesScreen() {
  const repo = useReputationRepository();
  const query = useBadges();
  let body;
  if (!repo) body = <AccountsOnly />;
  else if (isCupidRoleError(query.error)) body = <CupidRoleNeeded />;
  else if (query.isPending) body = <LoadingState label="Cargando tus insignias…" />;
  else if (!query.data) {
    body = (
      <ErrorState
        message="No hemos podido cargar las insignias."
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    const { items } = query.data;
    body = CATEGORIES.map(({ id, label }) => {
      const group = items.filter((b) => b.category === id);
      if (group.length === 0) return null;
      return (
        <View key={id} style={styles.section} testID={`category-${id}`}>
          <AppText variant="h2" accessibilityRole="header">
            {label}
          </AppText>
          {group.map((b) => (
            <BadgeItem key={b.id} badge={b} />
          ))}
        </View>
      );
    });
  }
  return (
    <ReputationPage title="Insignias" testID="badges-screen">
      {body}
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  section: { gap: spacing.md },
  item: { gap: spacing.sm },
  locked: { backgroundColor: colors.surfaceRaised },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
});
