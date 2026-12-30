import { useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { StyleSheet, useWindowDimensions, View } from 'react-native';

import { AppText, Button, Card, ErrorState, Icon, IconButton, LoadingState } from '@/components';
import { colors, radii, spacing } from '@/design';
import {
  earnedBadges,
  joinNames,
  LEVELS,
  LEVEL_COUNT,
  MESSAGES,
  MISSING_LABEL,
  nextBadge,
  RANKING_MIN_LEVEL,
  RANKING_MIN_RESULTS,
  REQUIREMENT_LABEL,
  requirementDetail,
  riseLabel,
  ringSegments,
  ringText,
  type BadgeView,
  type MyReputation,
} from '@/domain/reputation';
import { ownedRewards, perksForLevel, type RewardsOverview } from '@/domain/rewards';
import { DISCOVER_KEY, REWARDS_KEY, useRewards } from '@/features/rewards/hooks';
import { RewardCelebration } from '@/features/rewards/RewardCelebration';

import { BadgeMedal, BadgeTile } from './BadgeMedal';
import {
  BADGES_KEY,
  useBadges,
  useMyReputation,
  useRanking,
  useRankingParticipation,
  useReputationRepository,
} from './hooks';
import { LevelMedallion } from './LevelMedallion';
import { HowItWorksSheet, LogrosSettingsSheet } from './LogrosSheets';
import { LinkCard } from './parts';
import { PathTrack } from './PathTrack';
import { useNovelties } from './recognitions';
import { AccountsOnly, CupidRoleNeeded, isCupidRoleError, ReputationPage } from './ReputationPage';

const quoted = (names: string[]) => joinNames(names.map((n) => `«${n}»`));

function connectionsLine(n: number): string {
  if (n === 0) return 'Aún no ha nacido ninguna conexión de tus recomendaciones.';
  return n === 1
    ? '1 conexión ha nacido de tus recomendaciones.'
    : `${n} conexiones han nacido de tus recomendaciones.`;
}

/** Bloque 1 · Nivel y meta: el medallón manda; debajo, solo lo que falta y lo que se gana. */
function Hero({
  r,
  rewards,
  fresh,
  pop,
}: {
  r: MyReputation;
  rewards: RewardsOverview | undefined;
  fresh: number[];
  pop: boolean;
}) {
  const width = useWindowDimensions().width;
  // El nombre del nivel nunca se parte: medallón más pequeño en pantallas estrechas.
  const narrow = width < 360;
  const medallion = narrow ? 'md' : width < 410 ? 'ml' : 'lg';
  const next = r.progress.nextLevel;
  const segments = ringSegments(r.progress);
  const pending = r.progress.requirements.filter((q) => !q.met);
  const met = r.progress.requirements.length - pending.length;
  const perks = next !== null && rewards ? perksForLevel(next, rewards.items) : [];
  return (
    <Card style={styles.hero} testID="reputation-summary">
      <View style={styles.heroTop}>
        <LevelMedallion
          level={r.level}
          segments={segments}
          size={medallion}
          muted={r.paused}
          fresh={fresh}
          pop={pop}
          label="Avance hacia el siguiente nivel"
          valueText={ringText(r.progress)}
          value={Math.round((next === null ? 1 : r.progress.fraction) * 100)}
          testID="level-medallion"
        />
        <View style={styles.heroTitle}>
          <AppText variant="overline" tone="onNightMuted">
            Nivel {r.level} de {LEVEL_COUNT}
          </AppText>
          <AppText variant={narrow ? 'h2' : 'h1'} tone="onNight" accessibilityRole="header">
            {LEVELS[r.level].name}
          </AppText>
          <AppText tone="onNightMuted" testID="reputation-message">
            {r.paused ? MESSAGES.paused : connectionsLine(r.stats.connections)}
          </AppText>
        </View>
      </View>

      {r.paused ? null : next === null ? (
        <AppText tone="onNight" testID="reputation-goal">
          Has llegado al nivel más alto. Ahora cuenta mantener tus aciertos.
        </AppText>
      ) : (
        <View style={styles.goal} testID="reputation-goal">
          <AppText variant="bodyStrong" tone="onNight">
            Para ser {LEVELS[next].name} te falta:
          </AppText>
          {pending.map((q) => (
            <View
              key={q.id}
              style={styles.pending}
              accessible
              accessibilityLabel={`${REQUIREMENT_LABEL[q.id]}: ${requirementDetail(q)}`}
              testID={`requirement-${q.id}`}
            >
              <View style={styles.bullet} />
              <AppText tone="onNight" style={styles.flex}>
                {REQUIREMENT_LABEL[q.id]}
              </AppText>
              <AppText variant="label" tone="onNightMuted">
                {requirementDetail(q)}
              </AppText>
            </View>
          ))}
          {met > 0 ? (
            <View style={styles.pending} testID="requirements-met">
              <Icon name="checkmark-circle" size={18} color={colors.lime} />
              <AppText variant="caption" tone="onNightMuted">
                {met === 1 ? '1 requisito ya cumplido' : `${met} requisitos ya cumplidos`}
              </AppText>
            </View>
          ) : null}
          {perks.length > 0 ? (
            <View style={styles.perk} testID="level-perks">
              <Icon name="sparkles" size={18} color={colors.onLime} />
              <AppText variant="caption" style={styles.flex}>
                Al subir consigues {quoted(perks.map((p) => p.name))}
              </AppText>
            </View>
          ) : null}
        </View>
      )}
    </Card>
  );
}

/** Bloque 3 · Insignias: las tres últimas conseguidas y la siguiente, nunca el catálogo entero. */
function BadgeShelf({ badges, fresh }: { badges: BadgeView[]; fresh: string[] }) {
  const earned = earnedBadges(badges).slice(0, 3);
  const upcoming = nextBadge(badges);
  if (earned.length === 0 && !upcoming) return null;
  return (
    <View style={styles.shelf} testID="badge-shelf">
      {earned.map((b, i) => (
        <BadgeTile
          key={b.id}
          badge={b}
          state="earned"
          fresh={fresh.includes(b.id)}
          delay={i * 120}
        />
      ))}
      {upcoming ? (
        <BadgeTile badge={upcoming} state="next" caption={`Siguiente: ${upcoming.name}`} />
      ) : null}
    </View>
  );
}

/** Bloque 4 · Clasificación: secundaria; dice dónde estás o qué falta para entrar. */
function RankingSummary({ r }: { r: MyReputation }) {
  const router = useRouter();
  const participation = useRankingParticipation();
  const rk = r.ranking;
  const withPosition = rk.participating && rk.available && rk.position;
  const page = useRanking();
  const first = withPosition ? page.data?.pages[0] : undefined;
  const shared = first
    ? first.items.filter((e) => e.position === rk.position && !e.isMe).map((e) => e.firstName)
    : [];

  if (rk.missing.includes('level')) {
    return (
      <Card style={styles.block} testID="ranking-summary">
        <View style={styles.row}>
          <AppText variant="h2" style={styles.flex}>
            Clasificación
          </AppText>
          <Icon name="lock-closed-outline" size={20} color={colors.inkSubtle} />
        </View>
        <AppText tone="muted" testID="ranking-note">
          Se abre en el nivel {RANKING_MIN_LEVEL} ({LEVELS[RANKING_MIN_LEVEL].name}) con al menos{' '}
          {RANKING_MIN_RESULTS} recomendaciones con resultado. Es voluntaria.
        </AppText>
      </Card>
    );
  }
  if (withPosition) {
    const rise = riseLabel(rk.positionDelta);
    const total = first?.total;
    return (
      <LinkCard
        title="Clasificación"
        label={`Clasificación: ${rk.position}.º${total ? ` de ${total}` : ''}. Ver clasificación`}
        onPress={() => router.push('/reputation/ranking')}
        testID="ranking-position"
      >
        <View style={styles.row}>
          <AppText variant="display" tone="primary">
            {rk.position}.º
          </AppText>
          <View style={styles.flex}>
            {total ? <AppText variant="bodyStrong">de {total} Cupidos</AppText> : null}
            {shared.length > 0 ? (
              <AppText variant="caption" tone="muted" testID="ranking-shared">
                Compartido con {joinNames(shared)}
              </AppText>
            ) : null}
            {rise ? (
              <AppText variant="caption" tone="primary" testID="ranking-rise">
                {rise}
              </AppText>
            ) : null}
          </View>
        </View>
      </LinkCard>
    );
  }
  const note = !rk.participating
    ? rk.missing.length > 0
      ? `Aún no aparecerías. Falta: ${rk.missing.map((m) => MISSING_LABEL[m]).join('; ')}.`
      : null
    : rk.missing.length > 0
      ? `Aún no apareces. Falta: ${rk.missing.map((m) => MISSING_LABEL[m]).join('; ')}.`
      : !rk.available
        ? 'La clasificación se mostrará cuando haya suficientes Cupidos.'
        : 'Aparecerás en la próxima actualización de la clasificación.';
  return (
    <Card style={styles.block} testID="ranking-summary">
      <AppText variant="h2">Clasificación</AppText>
      {!rk.participating ? (
        <AppText tone="muted">
          Es voluntaria. Si entras, otros Cupidos verán tu nombre de pila, tu nivel y tus insignias;
          nunca fotos ni cifras.
        </AppText>
      ) : null}
      {note ? (
        <AppText testID="ranking-note" accessibilityLiveRegion="polite">
          {note}
        </AppText>
      ) : null}
      {!rk.participating ? (
        <Button
          label="Unirme a la clasificación"
          variant="secondary"
          icon="people"
          disabled={participation.isPending}
          onPress={() => participation.mutate(true)}
          testID="join-ranking"
        />
      ) : null}
      {rk.participating && rk.available ? (
        <Button
          label="Ver clasificación"
          variant="ghost"
          onPress={() => router.push('/reputation/ranking')}
          testID="open-ranking"
        />
      ) : null}
      {participation.isError ? (
        <AppText tone="accent" accessibilityRole="alert" testID="participation-error">
          No se ha podido guardar el cambio. Inténtalo de nuevo.
        </AppText>
      ) : null}
    </Card>
  );
}

/**
 * Pestaña «Logros» (`/reputation`, R3): cuatro bloques en este orden —nivel y meta (medallón con
 * anillo), «Tu camino», insignias y clasificación—. Los ajustes voluntarios van en «⋯» y las
 * novedades (nivel, insignias y recompensas) se celebran juntas una sola vez al entrar.
 * `inTab` quita «Atrás» (es la raíz de la pestaña); `active` = la pantalla está enfocada.
 */
export function ReputationScreen({
  inTab = false,
  active = true,
}: {
  inTab?: boolean;
  active?: boolean;
}) {
  const router = useRouter();
  const repo = useReputationRepository();
  const query = useMyReputation();
  const r = query.data;
  const rewards = useRewards(r !== undefined);
  const badges = useBadges(r !== undefined);
  const qc = useQueryClient();
  const wasActive = useRef(active);
  const [settings, setSettings] = useState(false);
  const [howTo, setHowTo] = useState(false);
  const { novelties, acknowledge } = useNovelties(r, active);

  // Las pestañas no se desmontan: al volver se piden de nuevo las recompensas e insignias.
  useEffect(() => {
    if (active && !wasActive.current) {
      void qc.invalidateQueries({ queryKey: REWARDS_KEY });
      void qc.invalidateQueries({ queryKey: DISCOVER_KEY });
      void qc.invalidateQueries({ queryKey: BADGES_KEY });
    }
    wasActive.current = active;
  }, [active, qc]);

  let body;
  if (!repo) body = <AccountsOnly />;
  else if (isCupidRoleError(query.error)) body = <CupidRoleNeeded />;
  else if (query.isPending) body = <LoadingState label="Cargando tus logros…" />;
  else if (!r) {
    body = (
      <ErrorState
        message="No hemos podido cargar tus logros."
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    const owned = rewards.data ? ownedRewards(rewards.data.items) : [];
    const catalog = badges.data;
    const nextReward = rewards.data?.items.find((x) => x.id === rewards.data?.nextReward);
    body = (
      <>
        <Hero
          r={r}
          rewards={rewards.data}
          fresh={novelties.freshSegments}
          pop={novelties.levelUp !== null}
        />
        <AppText variant="caption" tone="muted" style={styles.tip} testID="reputation-tip">
          Da «¡Flechazo!» solo cuando lo veas claro: «No encajan» nunca te resta.
        </AppText>

        <LinkCard
          title="Tu camino"
          aside={`${r.level} de ${LEVEL_COUNT}`}
          label={`Tu camino: nivel ${r.level} de ${LEVEL_COUNT}. Ver niveles y recompensas`}
          onPress={() => router.push('/rewards')}
          testID="open-rewards"
        >
          <PathTrack level={r.level} />
          <AppText variant="caption" tone="muted" testID="path-owned">
            {owned.length > 0
              ? `Tienes ${quoted(owned.map((o) => o.name))}.`
              : nextReward
                ? `Próxima recompensa: «${nextReward.name}».`
                : 'Cada nivel trae algo nuevo: míralo en tu camino.'}
          </AppText>
        </LinkCard>

        <LinkCard
          title="Insignias"
          aside={`${r.badgesEarned} de ${r.badgesTotal}`}
          label={`Insignias: ${r.badgesEarned} de ${r.badgesTotal} conseguidas. Ver todas`}
          onPress={() => router.push('/reputation/badges')}
          testID="open-badges"
        >
          {catalog ? (
            <BadgeShelf badges={catalog.items} fresh={novelties.badges} />
          ) : badges.isError ? (
            <AppText variant="caption" tone="muted">
              No se han podido cargar las insignias.
            </AppText>
          ) : null}
        </LinkCard>

        <RankingSummary r={r} />

        <Button
          label="¿Cómo se gana reputación?"
          variant="ghost"
          icon="information-circle-outline"
          onPress={() => setHowTo(true)}
          testID="open-how-it-works"
        />
        <LogrosSettingsSheet
          visible={settings}
          onClose={() => setSettings(false)}
          reputation={r}
          spotlight={rewards.data?.spotlight}
        />
        <HowItWorksSheet visible={howTo} onClose={() => setHowTo(false)} />
      </>
    );
  }

  // Las insignias nuevas se nombran con el catálogo: la celebración espera a tenerlo (si falla,
  // se celebra el resto sin nombrar ids).
  const badgesReady = novelties.badges.length === 0 || badges.data !== undefined || badges.isError;
  const newBadges = badges.data?.items.filter((b) => novelties.badges.includes(b.id)) ?? [];

  return (
    <ReputationPage
      title="Logros"
      inTab={inTab}
      testID="reputation-screen"
      actions={
        r ? (
          <IconButton
            icon="ellipsis-horizontal"
            label="Ajustes de Logros"
            onPress={() => setSettings(true)}
            testID="open-logros-settings"
          />
        ) : undefined
      }
    >
      {body}
      <RewardCelebration
        overview={rewards.data}
        active={active && !settings && !howTo && badgesReady}
        milestones={{
          levelUp: novelties.levelUp,
          badges: newBadges,
          onSeen: acknowledge,
          renderBadge: (b, i) => <BadgeMedal badge={b} state="earned" fresh delay={i * 120} />,
        }}
      />
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  hero: {
    backgroundColor: colors.night,
    borderColor: colors.stroke,
    gap: spacing.lg,
  },
  heroTop: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.lg },
  heroTitle: { flex: 1, minWidth: 128, gap: spacing.xs },
  goal: { gap: spacing.sm },
  pending: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  bullet: {
    width: spacing.sm,
    height: spacing.sm,
    borderRadius: radii.pill,
    backgroundColor: colors.primary,
    marginHorizontal: spacing.xs,
  },
  perk: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    marginTop: spacing.xs,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    borderRadius: radii.md,
    backgroundColor: colors.lime,
  },
  tip: { textAlign: 'center', paddingHorizontal: spacing.md },
  block: { gap: spacing.md },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  shelf: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.sm },
});
