import { useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useEffect, useRef } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, Chip, ErrorState, LoadingState, ToggleRow } from '@/components';
import { spacing } from '@/design';
import {
  deltaLabel,
  LEVELS,
  LEVEL_COUNT,
  MESSAGES,
  MISSING_LABEL,
  TIER_LABEL,
  TREND_LABEL,
  type MyReputation,
} from '@/domain/reputation';
import { activeCountLabel, PAUSED_MESSAGE } from '@/domain/rewards';
import { DiscoverCupids } from '@/features/rewards/DiscoverCupids';
import { DISCOVER_KEY, REWARDS_KEY, useRewards } from '@/features/rewards/hooks';
import { RewardCelebration } from '@/features/rewards/RewardCelebration';

import { HistoryChart } from './HistoryChart';
import {
  useMyReputation,
  useRankingParticipation,
  useReputationHistory,
  useReputationRepository,
} from './hooks';
import { ProgressBar, RequirementRow } from './parts';
import { AccountsOnly, CupidRoleNeeded, isCupidRoleError, ReputationPage } from './ReputationPage';

function rankingNote(r: MyReputation['ranking']): string | null {
  if (!r.participating) return null;
  if (r.missing.length > 0) {
    return `Aún no apareces. Falta: ${r.missing.map((m) => MISSING_LABEL[m]).join('; ')}.`;
  }
  if (!r.available) return 'La clasificación se mostrará cuando haya suficientes Cupidos.';
  if (r.position) return `Tu posición: ${r.position}.`;
  return 'Aparecerás en la próxima actualización de la clasificación.';
}

/**
 * Pestaña «Ranking» (`/reputation`): nivel, posición y participación voluntaria en la clasificación,
 * requisitos, evolución y cómo funciona, además de las recompensas y «Descubrir Cupidos» (Fase 11).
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
  const history = useReputationHistory();
  const participation = useRankingParticipation();
  const r = query.data;
  const rewards = useRewards(r !== undefined);
  const qc = useQueryClient();
  const wasActive = useRef(active);

  // Las pestañas no se desmontan: al volver se piden de nuevo las recompensas y «Descubrir».
  useEffect(() => {
    if (active && !wasActive.current) {
      void qc.invalidateQueries({ queryKey: REWARDS_KEY });
      void qc.invalidateQueries({ queryKey: DISCOVER_KEY });
    }
    wasActive.current = active;
  }, [active, qc]);

  let body;
  if (!repo) body = <AccountsOnly />;
  else if (isCupidRoleError(query.error)) body = <CupidRoleNeeded />;
  else if (query.isPending) body = <LoadingState label="Cargando tu reputación…" />;
  else if (!r) {
    body = (
      <ErrorState
        message="No hemos podido cargar tu reputación."
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    const next = r.progress.nextLevel;
    const note = rankingNote(r.ranking);
    body = (
      <>
        {r.ranking.participating && r.ranking.position ? (
          <Card style={styles.position} testID="ranking-position">
            <AppText variant="overline" tone="subtle">
              Tu posición
            </AppText>
            <AppText variant="display" tone="primary">
              {r.ranking.position}.º
            </AppText>
            {deltaLabel(r.ranking.positionDelta) ? (
              <AppText variant="caption" tone="muted">
                {deltaLabel(r.ranking.positionDelta)} esta semana
              </AppText>
            ) : null}
          </Card>
        ) : null}
        <Card style={styles.section} testID="reputation-summary">
          <AppText variant="overline" tone="subtle">
            Nivel {r.level} de {LEVEL_COUNT}
          </AppText>
          <AppText variant="h2" accessibilityRole="header">
            {LEVELS[r.level].name}
          </AppText>
          <AppText tone="muted">{LEVELS[r.level].description}</AppText>
          <View style={styles.chips}>
            <Chip label={`Sello: ${TIER_LABEL[r.tier]}`} size="sm" />
            {r.trend ? <Chip label={TREND_LABEL[r.trend]} size="sm" tone="outline" /> : null}
          </View>
          <AppText variant="bodyStrong" testID="reputation-message">
            {MESSAGES[r.paused ? 'paused' : r.message]}
          </AppText>
          <AppText variant="caption" tone="muted" testID="reputation-stats">
            Recomendaciones: {r.stats.recommendations} · Conexiones: {r.stats.connections} · Meses
            con conexiones: {r.stats.months}
          </AppText>
        </Card>

        {rewards.data ? (
          <View style={styles.section}>
            {rewards.data.paused ? (
              <AppText variant="caption" tone="muted">
                {PAUSED_MESSAGE}
              </AppText>
            ) : null}
            <Button
              label={`Recompensas · ${activeCountLabel(rewards.data.activeCount)}`}
              variant="soft"
              icon="sparkles"
              onPress={() => router.push('/rewards')}
              testID="open-rewards"
            />
          </View>
        ) : rewards.isError ? (
          <Button
            label="Recompensas"
            variant="soft"
            icon="sparkles"
            onPress={() => router.push('/rewards')}
            testID="open-rewards"
          />
        ) : null}
        <DiscoverCupids />

        <View style={styles.section}>
          <AppText variant="h2" accessibilityRole="header">
            Clasificación
          </AppText>
          <ToggleRow
            icon="people"
            title="Aparecer en la clasificación"
            description="Voluntario. Puedes salir cuando quieras."
            value={r.ranking.participating}
            disabled={participation.isPending}
            onValueChange={(value) => participation.mutate(value)}
            testID="toggle-ranking"
          />
          <AppText variant="caption" tone="muted">
            Si participas, otros Cupidos verán tu nombre de pila, tu nivel y tus insignias. Nunca
            fotos ni cifras.
          </AppText>
          {note ? (
            <AppText testID="ranking-note" accessibilityLiveRegion="polite">
              {note}
            </AppText>
          ) : null}
          {participation.isError ? (
            <AppText tone="accent" accessibilityRole="alert" testID="participation-error">
              No se ha podido guardar el cambio. Inténtalo de nuevo.
            </AppText>
          ) : null}
        </View>

        <View style={styles.section}>
          <AppText variant="h2" accessibilityRole="header">
            {next === null ? 'Nivel más alto' : `Para llegar a ${LEVELS[next].name}`}
          </AppText>
          {next === null ? (
            <AppText tone="muted">Has llegado al nivel más alto.</AppText>
          ) : (
            <>
              <ProgressBar
                fraction={r.progress.fraction}
                label="Avance hacia el siguiente nivel"
                valueText={`${r.progress.requirements.filter((q) => q.met).length} de ${r.progress.requirements.length} requisitos cumplidos`}
              />
              {r.progress.requirements.map((q) => (
                <RequirementRow key={q.id} requirement={q} />
              ))}
            </>
          )}
        </View>

        <View style={styles.section}>
          <AppText variant="h2" accessibilityRole="header">
            Evolución
          </AppText>
          {history.data ? (
            <HistoryChart history={history.data} />
          ) : history.isError ? (
            <Button
              label="Volver a cargar la evolución"
              variant="secondary"
              icon="refresh"
              onPress={() => void history.refetch()}
            />
          ) : (
            <LoadingState label="Cargando la evolución…" />
          )}
        </View>

        <View style={styles.section} testID="how-it-works">
          <AppText variant="h2" accessibilityRole="header">
            Cómo funciona
          </AppText>
          <AppText tone="muted">Importa más acertar que recomendar mucho.</AppText>
          <AppText tone="muted">
            Cuentan los resultados de tus recomendaciones: aceptación mutua, constancia y conexiones
            que van a más. No cuentan los votos ni los mensajes.
          </AppText>
          <AppText tone="muted">
            Nunca se muestra quién dijo que no ni datos de parejas concretas.
          </AppText>
        </View>
      </>
    );
  }

  return (
    <ReputationPage
      title="Ranking"
      inTab={inTab}
      testID="reputation-screen"
      footer={
        r ? (
          <View style={styles.actions}>
            <Button
              label="Insignias"
              variant="secondary"
              style={styles.flex}
              onPress={() => router.push('/reputation/badges')}
              testID="open-badges"
            />
            <Button
              label="Clasificación"
              style={styles.flex}
              onPress={() => router.push('/reputation/ranking')}
              testID="open-ranking"
            />
          </View>
        ) : undefined
      }
    >
      {body}
      <RewardCelebration overview={rewards.data} active={active} />
    </ReputationPage>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  section: { gap: spacing.md },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  actions: { flexDirection: 'row', gap: spacing.sm },
  position: { alignItems: 'flex-start', gap: spacing.xs },
});
