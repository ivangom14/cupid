import { useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Modal, ScrollView, StyleSheet, useWindowDimensions, View } from 'react-native';

import { AppText, Button, Card } from '@/components';
import { colors, CONTENT_MAX_WIDTH, spacing } from '@/design';
import type { RewardsRepository } from '@/data/repositories';
import { LEVELS, type BadgeView, type LevelId } from '@/domain/reputation';
import type { RewardsOverview } from '@/domain/rewards';
import { useReducedMotion } from '@/lib/motion';

import { REWARDS_KEY, useRewardsRepository } from './hooks';
import { RewardIcon } from './parts';

/**
 * Celebraciones ya cerradas en esta sesión, por cuenta (el repositorio cambia al cambiar de
 * ámbito). Aunque falle el `PUT /seen`, no vuelven a mostrarse.
 */
const dismissed = new WeakMap<RewardsRepository, Set<string>>();

function dismissedFor(repo: RewardsRepository): Set<string> {
  const found = dismissed.get(repo);
  if (found) return found;
  const created = new Set<string>();
  dismissed.set(repo, created);
  return created;
}

/** Hitos de reputación detectados en el cliente desde la última visita (R3). */
export interface Milestones {
  levelUp: LevelId | null;
  badges: Pick<BadgeView, 'id' | 'name' | 'icon'>[];
  /** La persona cerró la celebración: se guardan como vistos. */
  onSeen: () => void;
  /** Medalla de insignia (la pinta la pestaña, que conoce el diseño de insignias). */
  renderBadge?: (badge: Pick<BadgeView, 'icon'>, index: number) => React.ReactNode;
}

/**
 * Celebración única (R3): agrupa en una sola tarjeta la subida de nivel, las insignias nuevas y las
 * recompensas sin ver, en lugar de un aviso por recompensa. Un solo «Seguir» marca todo como visto
 * (`PUT /seen` con todos los ids). Solo con la pantalla enfocada (nunca encima de una votación, una
 * decisión o el chat). Con «reducir movimiento» aparece sin animación.
 */
export function RewardCelebration({
  overview,
  active = true,
  milestones,
}: {
  overview: RewardsOverview | undefined;
  active?: boolean;
  milestones?: Milestones;
}) {
  const repo = useRewardsRepository();
  const router = useRouter();
  const qc = useQueryClient();
  const reduced = useReducedMotion();
  const { height } = useWindowDimensions();
  const [, setClosed] = useState(0);
  if (!active) return null;
  const grants =
    repo && overview
      ? overview.celebrate.filter(
          (g) => !dismissedFor(repo).has(g.id) && overview.items.some((r) => r.id === g.rewardId),
        )
      : [];
  const rewards = grants.flatMap((g) => {
    const reward = overview?.items.find((r) => r.id === g.rewardId);
    return reward ? [{ grant: g, reward }] : [];
  });
  const levelUp = milestones?.levelUp ?? null;
  const badges = milestones?.badges ?? [];
  if (rewards.length === 0 && levelUp === null && badges.length === 0) return null;

  const close = () => {
    milestones?.onSeen();
    if (repo && grants.length > 0) {
      const ids = grants.map((g) => g.id);
      ids.forEach((id) => dismissedFor(repo).add(id));
      repo
        .markSeen(ids)
        .then(() => qc.invalidateQueries({ queryKey: REWARDS_KEY }))
        .catch(() => undefined);
    }
    setClosed((n) => n + 1);
  };
  const viewOne = () => {
    const only = rewards.length === 1 ? rewards[0] : undefined;
    close();
    router.push(only ? `/rewards/${only.reward.id}` : '/rewards');
  };

  const title =
    levelUp !== null
      ? `¡Ya eres ${LEVELS[levelUp].name}!`
      : badges.length > 0 && rewards.length === 0
        ? badges.length === 1
          ? 'Nueva insignia'
          : `${badges.length} insignias nuevas`
        : rewards.length === 1 && badges.length === 0
          ? `Has desbloqueado «${rewards[0]?.reward.name}»`
          : 'Tienes novedades';
  const count = (levelUp ? 1 : 0) + badges.length + rewards.length;

  return (
    <Modal
      visible
      transparent
      animationType={reduced ? 'none' : 'fade'}
      onRequestClose={close}
      accessibilityViewIsModal
    >
      <View style={styles.backdrop}>
        <Card
          style={[styles.card, { maxHeight: Math.round(height * 0.86) }]}
          testID="reward-celebration"
        >
          <ScrollView contentContainerStyle={styles.content}>
            <AppText variant="overline" tone="subtle" style={styles.text}>
              {count === 1 ? 'Novedad' : `${count} novedades desde tu última visita`}
            </AppText>
            <AppText variant="h2" style={styles.text} accessibilityRole="header">
              {title}
            </AppText>
            {levelUp !== null ? (
              <AppText tone="muted" style={styles.text} testID="celebration-level">
                {LEVELS[levelUp].description}
              </AppText>
            ) : null}
            {badges.length > 0 ? (
              <View style={styles.list} testID="celebration-badges">
                {badges.map((b, i) => (
                  <View key={b.id} style={styles.item}>
                    {milestones?.renderBadge?.(b, i)}
                    <AppText variant="bodyStrong" style={styles.flex}>
                      Insignia «{b.name}»
                    </AppText>
                  </View>
                ))}
              </View>
            ) : null}
            {rewards.length > 0 ? (
              <View style={styles.list} testID="celebration-rewards">
                {rewards.map(({ grant, reward }) => (
                  <View key={grant.id} style={styles.item}>
                    <RewardIcon icon={reward.icon} />
                    <View style={styles.flex}>
                      <AppText variant="bodyStrong">«{reward.name}»</AppText>
                      <AppText variant="caption" tone="muted">
                        {reward.benefitText}
                      </AppText>
                    </View>
                  </View>
                ))}
              </View>
            ) : null}
          </ScrollView>
          <View style={styles.actions}>
            <Button label="Seguir" onPress={close} testID="celebration-dismiss" />
            {rewards.length > 0 ? (
              <Button
                label={rewards.length === 1 ? 'Ver recompensa' : 'Ver tu camino'}
                variant="ghost"
                onPress={viewOne}
                testID="celebration-view"
              />
            ) : null}
          </View>
        </Card>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: colors.overlay,
    alignItems: 'center',
    justifyContent: 'center',
    padding: spacing.lg,
  },
  card: { width: '100%', maxWidth: CONTENT_MAX_WIDTH, gap: spacing.md },
  content: { alignItems: 'stretch', gap: spacing.md },
  text: { textAlign: 'center' },
  list: { gap: spacing.sm },
  item: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  flex: { flex: 1 },
  actions: { width: '100%', gap: spacing.sm },
});
