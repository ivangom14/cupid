import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Card, Icon } from '@/components';
import { pressFeedback } from '@/components/interaction';
import { colors, MIN_TOUCH, spacing } from '@/design';
import { CATEGORY_LABEL, rewardHint, STATE_LABEL, type RewardView } from '@/domain/rewards';
import { useFocusVisible } from '@/platform';

import { RewardIcon } from './parts';

/** Fila de una recompensa del catálogo; toda la tarjeta abre el detalle. */
export function RewardCard({ reward, onPress }: { reward: RewardView; onPress: () => void }) {
  const { focusVisible, focusProps } = useFocusVisible();
  const hint = rewardHint(reward);
  const meta = `${CATEGORY_LABEL[reward.category]} · ${STATE_LABEL[reward.state]}`;
  const muted = reward.state !== 'active' && reward.state !== 'unlocked';
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={[reward.name, meta, hint].filter(Boolean).join(', ')}
      onPress={onPress}
      testID={`reward-${reward.id}`}
      {...focusProps}
      style={(state) => [styles.pressable, pressFeedback(state, undefined, focusVisible)]}
    >
      <Card style={styles.card}>
        <RewardIcon icon={reward.icon} muted={muted} />
        <View style={styles.flex}>
          <AppText variant="bodyStrong">{reward.name}</AppText>
          <AppText variant="caption" tone="muted">
            {meta}
          </AppText>
          {hint ? (
            <AppText variant="caption" tone="subtle">
              {hint}
            </AppText>
          ) : null}
        </View>
        <Icon name="chevron-forward" size={20} color={colors.inkSubtle} />
      </Card>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  pressable: { minHeight: MIN_TOUCH },
  card: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
});
