import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, ErrorState, LoadingState, Sheet } from '@/components';
import { pressFeedback } from '@/components/interaction';
import { MIN_TOUCH, radii, spacing } from '@/design';
import { formatDate, nextBadge, type BadgeCategory, type BadgeView } from '@/domain/reputation';
import { useFocusVisible } from '@/platform';

import { BadgeMedal, type MedalState } from './BadgeMedal';
import { useBadges, useReputationRepository } from './hooks';
import { ProgressBar } from './parts';
import { AccountsOnly, CupidRoleNeeded, isCupidRoleError, ReputationPage } from './ReputationPage';

const CATEGORIES: { id: BadgeCategory; label: string }[] = [
  { id: 'quality', label: 'Calidad' },
  { id: 'consistency', label: 'Constancia' },
  { id: 'experience', label: 'Experiencia' },
];

const stateText = (b: BadgeView) =>
  b.earned ? `Conseguida${b.earnedAt ? ` el ${formatDate(b.earnedAt)}` : ''}` : 'Pendiente';

/** Celda de la cuadrícula: medalla y nombre; abre el detalle. */
function BadgeCell({
  badge,
  state,
  onPress,
}: {
  badge: BadgeView;
  state: MedalState;
  onPress: () => void;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${badge.name}. ${stateText(badge)}${state === 'next' ? '. La siguiente' : ''}`}
      onPress={onPress}
      testID={`badge-${badge.id}`}
      {...focusProps}
      style={(s) => [styles.cell, pressFeedback(s, undefined, focusVisible)]}
    >
      <BadgeMedal badge={badge} state={state} size="md" />
      <AppText variant="caption" style={styles.center} numberOfLines={2}>
        {badge.name}
      </AppText>
      {state === 'next' ? (
        <AppText variant="overline" tone="primary">
          Siguiente
        </AppText>
      ) : null}
    </Pressable>
  );
}

function BadgeDetail({ badge, onClose }: { badge: BadgeView | null; onClose: () => void }) {
  return (
    <Sheet
      visible={badge !== null}
      title={badge?.name ?? ''}
      onClose={onClose}
      testID="badge-detail"
    >
      {badge ? (
        <>
          <View style={styles.detailMedal}>
            <BadgeMedal badge={badge} state={badge.earned ? 'earned' : 'locked'} size="lg" />
          </View>
          <AppText variant="bodyStrong" style={styles.center}>
            {stateText(badge)}
          </AppText>
          <AppText tone="muted">{badge.earned ? badge.description : badge.howTo}</AppText>
          {!badge.earned && typeof badge.progress === 'number' ? (
            <ProgressBar fraction={badge.progress} label={`Avance de ${badge.name}`} />
          ) : null}
        </>
      ) : null}
    </Sheet>
  );
}

/**
 * `/reputation/badges` (R3): cuadrícula de medallas por categoría. Conseguidas en limón, la
 * siguiente con borde mandarina y el resto con candado; el detalle (fecha o cómo conseguirla y el
 * avance visible) se abre en una hoja.
 */
export function BadgesScreen() {
  const repo = useReputationRepository();
  const query = useBadges();
  const [open, setOpen] = useState<BadgeView | null>(null);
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
    const upcoming = nextBadge(items)?.id;
    const earned = items.filter((b) => b.earned).length;
    body = (
      <>
        <AppText tone="muted" testID="badges-count">
          {earned === 0
            ? 'Aún no tienes insignias. La primera llega con tu primera conexión.'
            : `Tienes ${earned} de ${items.length}.`}
        </AppText>
        {CATEGORIES.map(({ id, label }) => {
          const group = items.filter((b) => b.category === id);
          if (group.length === 0) return null;
          return (
            <View key={id} style={styles.section} testID={`category-${id}`}>
              <AppText variant="h2" accessibilityRole="header">
                {label}
              </AppText>
              <View style={styles.grid}>
                {group.map((b) => (
                  <BadgeCell
                    key={b.id}
                    badge={b}
                    state={b.earned ? 'earned' : b.id === upcoming ? 'next' : 'locked'}
                    onPress={() => setOpen(b)}
                  />
                ))}
              </View>
            </View>
          );
        })}
        <BadgeDetail badge={open} onClose={() => setOpen(null)} />
      </>
    );
  }
  return (
    <ReputationPage title="Insignias" testID="badges-screen">
      {body}
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.md },
  grid: { flexDirection: 'row', flexWrap: 'wrap', rowGap: spacing.lg },
  cell: {
    width: '33.33%',
    minHeight: MIN_TOUCH,
    alignItems: 'center',
    gap: spacing.xs,
    paddingHorizontal: spacing.xs,
    borderRadius: radii.md,
  },
  center: { textAlign: 'center' },
  detailMedal: { alignItems: 'center', paddingVertical: spacing.sm },
});
