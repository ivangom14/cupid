import { useState } from 'react';
import { Modal, StyleSheet, View } from 'react-native';
import { useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';

import { AppText, Button, Card } from '@/components';
import { colors, CONTENT_MAX_WIDTH, spacing } from '@/design';
import type { RewardsRepository } from '@/data/repositories';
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

/**
 * «Has desbloqueado …», de una en una. Solo se monta en «Ranking» y en el centro de recompensas,
 * y solo con la pantalla enfocada (nunca encima de una votación, una decisión o el chat).
 */
export function RewardCelebration({
  overview,
  active = true,
}: {
  overview: RewardsOverview | undefined;
  active?: boolean;
}) {
  const repo = useRewardsRepository();
  const router = useRouter();
  const qc = useQueryClient();
  const reduced = useReducedMotion();
  const [, setClosed] = useState(0);
  if (!repo || !overview || !active) return null;
  const grant = overview.celebrate.find((g) => !dismissedFor(repo).has(g.id));
  const reward = grant && overview.items.find((r) => r.id === grant.rewardId);
  if (!grant || !reward) return null;

  const close = () => {
    dismissedFor(repo).add(grant.id);
    setClosed((n) => n + 1);
    repo
      .markSeen([grant.id])
      .then(() => qc.invalidateQueries({ queryKey: REWARDS_KEY }))
      .catch(() => undefined);
  };
  const view = () => {
    close();
    router.push(`/rewards/${reward.id}`);
  };

  return (
    <Modal
      visible
      transparent
      animationType={reduced ? 'none' : 'fade'}
      onRequestClose={close}
      accessibilityViewIsModal
    >
      <View style={styles.backdrop}>
        <Card style={styles.card} testID="reward-celebration">
          <RewardIcon icon={reward.icon} />
          <AppText variant="h2" style={styles.text} accessibilityRole="header">
            Has desbloqueado «{reward.name}»
          </AppText>
          <AppText tone="muted" style={styles.text}>
            {reward.benefitText}
          </AppText>
          <View style={styles.actions}>
            <Button label="Ver recompensa" onPress={view} testID="celebration-view" />
            <Button
              label="Entendido"
              variant="ghost"
              onPress={close}
              testID="celebration-dismiss"
            />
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
  card: { width: '100%', maxWidth: CONTENT_MAX_WIDTH, alignItems: 'center', gap: spacing.md },
  text: { textAlign: 'center' },
  actions: { width: '100%', gap: spacing.sm },
});
