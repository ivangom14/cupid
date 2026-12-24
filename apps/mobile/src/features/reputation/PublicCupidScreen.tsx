import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Card, Chip, EmptyState, ErrorState, Icon, LoadingState } from '@/components';
import { colors, spacing } from '@/design';
import { formatDate, LEVELS, ReputationError, TIER_LABEL } from '@/domain/reputation';

import { useBadges, usePublicCupid, useReputationRepository } from './hooks';
import { badgeIcon, Monogram } from './parts';
import { AccountsOnly, CupidRoleNeeded, isCupidRoleError, ReputationPage } from './ReputationPage';

/** `/reputation/cupid/[handle]`: perfil público de un Cupido clasificado. Sin fotos. */
export function PublicCupidScreen({ handle }: { handle: string }) {
  const router = useRouter();
  const repo = useReputationRepository();
  const query = usePublicCupid(handle);
  const badges = useBadges(repo !== undefined);
  const data = query.data;

  let body;
  if (!repo) body = <AccountsOnly />;
  else if (isCupidRoleError(query.error)) body = <CupidRoleNeeded />;
  else if (query.error instanceof ReputationError && query.error.code === 'cupid_not_found') {
    body = (
      <EmptyState
        title="Este Cupido ya no aparece en la clasificación"
        actionLabel="Ver la clasificación"
        onAction={() => router.replace('/reputation/ranking')}
      />
    );
  } else if (query.isPending) body = <LoadingState label="Cargando el perfil…" />;
  else if (!data) {
    body = (
      <ErrorState
        message="No hemos podido cargar este perfil."
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    body = (
      <>
        <View style={styles.head} testID="public-cupid">
          <Monogram name={data.firstName} size="lg" />
          <AppText variant="h1" accessibilityRole="header">
            {data.firstName}
          </AppText>
          <AppText variant="bodyStrong">{LEVELS[data.level].name}</AppText>
          <View style={styles.chips}>
            <Chip label={`Sello: ${TIER_LABEL[data.tier]}`} size="sm" />
            <Chip label={`Posición ${data.position}`} size="sm" tone="outline" />
            {data.isMe ? <Chip label="Eres tú" size="sm" tone="lime" /> : null}
          </View>
        </View>
        <View style={styles.section}>
          <AppText variant="h2" accessibilityRole="header">
            Insignias
          </AppText>
          {data.badges.length === 0 ? (
            <AppText tone="muted">Todavía sin insignias.</AppText>
          ) : (
            data.badges.map((earned) => {
              const badge = badges.data?.items.find((b) => b.id === earned.id);
              if (!badge) return null;
              return (
                <Card key={earned.id} style={styles.badge} testID={`public-badge-${earned.id}`}>
                  <Icon name={badgeIcon(badge.icon)} size={24} color={colors.primary} />
                  <View style={styles.flex}>
                    <AppText variant="bodyStrong">{badge.name}</AppText>
                    <AppText variant="caption" tone="muted">
                      {formatDate(earned.earnedAt)}
                    </AppText>
                  </View>
                </Card>
              );
            })
          )}
        </View>
      </>
    );
  }
  return (
    <ReputationPage title="Cupido" testID="public-cupid-screen">
      {body}
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  head: { alignItems: 'center', gap: spacing.sm },
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'center',
    gap: spacing.sm,
  },
  section: { gap: spacing.md },
  badge: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
});
