import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, ErrorState, LoadingState } from '@/components';
import { colors, levelColors, radii, spacing, strokes } from '@/design';
import {
  formatDate,
  LEVELS,
  LEVEL_COUNT,
  REQUIREMENT_LABEL,
  requirementDetail,
  type LevelId,
  type MyReputation,
  type ReputationHistory,
} from '@/domain/reputation';
import {
  activeCountLabel,
  badgeRewards,
  ON_HOLD_MESSAGE,
  PAUSED_MESSAGE,
  perksForLevel,
  requirementText,
  type RewardsOverview,
  type RewardView,
} from '@/domain/rewards';
import { useBadges, useMyReputation, useReputationHistory } from '@/features/reputation/hooks';
import {
  CupidRoleNeeded,
  isCupidRoleError,
  ReputationPage,
} from '@/features/reputation/ReputationPage';

import { useRewards, useRewardsRepository } from './hooks';
import { RewardCard } from './RewardCard';
import { RewardCelebration } from './RewardCelebration';
import { loadMessage, RewardsAccountsOnly } from './shared';

const LEVEL_IDS: LevelId[] = [1, 2, 3, 4, 5, 6];
const NODE = 40;

function Summary({
  data,
  badgeName,
}: {
  data: RewardsOverview;
  badgeName: (id: string) => string | undefined;
}) {
  const next: RewardView | undefined = data.items.find((r) => r.id === data.nextReward);
  const unmet = next?.requirements.filter((r) => !r.met) ?? [];
  return (
    <View style={styles.summary} testID="rewards-summary">
      <AppText variant="bodyStrong">{activeCountLabel(data.activeCount)}</AppText>
      {next && unmet.length > 0 ? (
        <AppText tone="muted" testID="rewards-next">
          Próxima: {next.name}. Te falta:{' '}
          {unmet.map((r) => requirementText(r, badgeName)).join(' y ')}.
        </AppText>
      ) : null}
      {data.unlockedCount === 0 ? (
        <AppText tone="muted" testID="rewards-empty">
          Aún no tienes recompensas. Llegan cuando tus recomendaciones acaban en conexiones de
          calidad y subes de nivel o consigues insignias. No hace falta recomendar más.
        </AppText>
      ) : null}
    </View>
  );
}

/** Fecha en que se alcanzó un nivel (el último cambio hacia él; el actual, `levelSince`). */
function reachedAt(
  level: LevelId,
  rep: MyReputation | undefined,
  history: ReputationHistory | undefined,
): string | null {
  if (rep && level === rep.level) return rep.levelSince;
  const change = history?.levelChanges.filter((c) => c.toLevel === level).at(-1);
  return change?.at ?? null;
}

/** Un nivel del camino: nodo, nombre, estado y lo que trae. */
function Step({
  level,
  current,
  rep,
  history,
  perks,
  onOpen,
  last,
}: {
  level: LevelId;
  current: LevelId | undefined;
  rep: MyReputation | undefined;
  history: ReputationHistory | undefined;
  perks: RewardView[];
  onOpen: (id: string) => void;
  last: boolean;
}) {
  const reached = current !== undefined && level <= current;
  const isCurrent = level === current;
  const isNext = rep?.progress.nextLevel === level;
  const date = reached ? reachedAt(level, rep, history) : null;
  const status = isCurrent
    ? 'Tu nivel'
    : reached
      ? 'Conseguido'
      : isNext
        ? 'Siguiente'
        : 'Por llegar';
  return (
    <View style={styles.step} testID={`path-level-${level}`}>
      <View style={styles.rail}>
        <View
          style={[
            styles.node,
            reached
              ? { backgroundColor: levelColors[level].bg, borderColor: colors.stroke }
              : styles.nodeLocked,
            isCurrent && styles.nodeCurrent,
          ]}
          aria-hidden
        >
          <AppText
            variant="bodyStrong"
            style={{ color: reached ? levelColors[level].fg : colors.inkSubtle }}
          >
            {level}
          </AppText>
        </View>
        {last ? null : (
          <View
            style={[styles.link, current !== undefined && level < current && styles.linkDone]}
          />
        )}
      </View>
      <View style={styles.stepBody}>
        <View style={styles.stepHead}>
          <AppText variant="title" accessibilityRole="header" style={styles.flex}>
            {LEVELS[level].name}
          </AppText>
          <AppText variant="caption" tone={isCurrent || isNext ? 'primary' : 'muted'}>
            {status}
          </AppText>
        </View>
        {date ? (
          <AppText variant="caption" tone="muted">
            Desde el {formatDate(date)}
          </AppText>
        ) : (
          <AppText variant="caption" tone="muted">
            {LEVELS[level].description}
          </AppText>
        )}
        {isNext && rep ? (
          <Card style={styles.needs} testID="path-next-requirements">
            {rep.progress.requirements.map((q) => (
              <View
                key={q.id}
                style={styles.needRow}
                accessible
                accessibilityLabel={`${REQUIREMENT_LABEL[q.id]}: ${requirementDetail(q)}`}
              >
                <AppText variant="caption" style={styles.flex}>
                  {REQUIREMENT_LABEL[q.id]}
                </AppText>
                <AppText variant="label" tone={q.met ? 'muted' : 'primary'}>
                  {q.met ? 'Cumplido' : requirementDetail(q)}
                </AppText>
              </View>
            ))}
          </Card>
        ) : null}
        {perks.map((r) => (
          <RewardCard key={r.id} reward={r} onPress={() => onOpen(r.id)} />
        ))}
      </View>
    </View>
  );
}

/**
 * `/rewards` · «Tu camino» (R3): los seis niveles en vertical con lo que trae cada uno, lo que falta
 * para el siguiente y, aparte, las recompensas que llegan con insignias. Las reglas no cambian: cada
 * recompensa va en el nivel mínimo que pide su condición (las repetibles, en cada nivel nuevo).
 */
export function RewardsScreen({ active = true }: { active?: boolean }) {
  const router = useRouter();
  const repo = useRewardsRepository();
  const query = useRewards();
  const rep = useMyReputation();
  const history = useReputationHistory();
  const badges = useBadges(repo !== undefined);
  const data = query.data;
  const badgeName = (id: string) => badges.data?.items.find((b) => b.id === id)?.name;
  const open = (id: string) => router.push(`/rewards/${id}`);

  let body;
  if (!repo) body = <RewardsAccountsOnly />;
  else if (isCupidRoleError(query.error)) body = <CupidRoleNeeded />;
  else if (query.isPending) body = <LoadingState label="Cargando tu camino…" />;
  else if (!data) {
    body = (
      <ErrorState
        message={loadMessage(query.error, 'No hemos podido cargar tus recompensas.')}
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    const current = (rep.data?.level ?? data.level) as LevelId;
    const shown = new Set<string>();
    const steps = LEVEL_IDS.map((level) => {
      // Cada recompensa una sola vez en el camino: en el primer nivel que la da.
      const perks = perksForLevel(level, data.items).filter((r) => !shown.has(r.id));
      perks.forEach((r) => shown.add(r.id));
      return { level, perks };
    });
    const withBadges = badgeRewards(data.items);
    const others = data.items.filter(
      (r) => !shown.has(r.id) && !withBadges.some((b) => b.id === r.id),
    );
    body = (
      <>
        {data.paused ? (
          <AppText variant="bodyStrong" accessibilityRole="alert" testID="rewards-paused">
            {PAUSED_MESSAGE}
          </AppText>
        ) : null}
        {data.onHold ? (
          <AppText variant="bodyStrong" accessibilityRole="alert" testID="rewards-on-hold">
            {ON_HOLD_MESSAGE}
          </AppText>
        ) : null}
        <Summary data={data} badgeName={badgeName} />
        <View testID="path-levels" accessibilityLabel={`Nivel ${current} de ${LEVEL_COUNT}`}>
          {steps.map((s, i) => (
            <Step
              key={s.level}
              level={s.level}
              current={current}
              rep={rep.data}
              history={history.data}
              perks={s.perks}
              onOpen={open}
              last={i === steps.length - 1}
            />
          ))}
        </View>
        {withBadges.length > 0 ? (
          <View style={styles.section} testID="rewards-badges">
            <AppText variant="h2" accessibilityRole="header">
              También con insignias
            </AppText>
            {withBadges.map((r) => (
              <View key={r.id} style={styles.badgeReward}>
                <RewardCard reward={r} onPress={() => open(r.id)} />
                <AppText variant="caption" tone="muted">
                  {r.requirements.map((q) => requirementText(q, badgeName)).join(' · ')}
                </AppText>
              </View>
            ))}
          </View>
        ) : null}
        {others.length > 0 ? (
          <View style={styles.section} testID="rewards-others">
            {others.map((r) => (
              <RewardCard key={r.id} reward={r} onPress={() => open(r.id)} />
            ))}
          </View>
        ) : null}
      </>
    );
  }

  return (
    <ReputationPage
      title="Tu camino"
      testID="rewards-screen"
      footer={
        data ? (
          <Button
            label="Historial de recompensas"
            variant="secondary"
            onPress={() => router.push('/rewards/history')}
            testID="open-reward-history"
          />
        ) : undefined
      }
    >
      {body}
      <RewardCelebration overview={data} active={active} />
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  summary: { gap: spacing.xs },
  section: { gap: spacing.md },
  step: { flexDirection: 'row', gap: spacing.md },
  rail: { alignItems: 'center', width: NODE },
  node: {
    width: NODE,
    height: NODE,
    borderRadius: radii.pill,
    borderWidth: strokes.ink,
    alignItems: 'center',
    justifyContent: 'center',
  },
  nodeCurrent: { borderWidth: strokes.bold },
  nodeLocked: {
    backgroundColor: colors.surfaceRaised,
    borderColor: colors.inkSubtle,
    borderStyle: 'dashed',
  },
  link: {
    flex: 1,
    width: strokes.bold,
    minHeight: spacing.xl,
    backgroundColor: colors.border,
    marginVertical: spacing.xxs,
  },
  linkDone: { backgroundColor: colors.primary },
  stepBody: { flex: 1, gap: spacing.sm, paddingBottom: spacing.xl },
  stepHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, minHeight: NODE },
  needs: { gap: spacing.sm },
  needRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  badgeReward: { gap: spacing.xs },
});
