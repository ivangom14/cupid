import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  EmptyState,
  ErrorState,
  IconButton,
  ProfileDetailSheet,
  Screen,
  ScreenHeader,
} from '@/components';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import type { Recommendation } from '@/domain';

import { useRecommendations, useRespond } from './hooks';
import { RecommendationCard } from './RecommendationCard';
import { ReviewedRow } from './ReviewedRow';

type Filter = 'new' | 'reviewed';

function SkeletonCard() {
  return (
    <View
      style={styles.skeleton}
      accessibilityRole="progressbar"
      accessibilityLabel="Cargando propuestas…"
    />
  );
}

export function RecommendationsScreen() {
  const query = useRecommendations();
  const respond = useRespond();
  const [filter, setFilter] = useState<Filter>('new');
  const [index, setIndex] = useState(0);
  const [sheetId, setSheetId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const all = query.data ?? [];
  const pending = all.filter((r) => r.status === 'pending');
  const reviewed = all.filter((r) => r.status !== 'pending');
  const current = Math.min(index, Math.max(0, pending.length - 1));
  const sheetRec = all.find((r) => r.id === sheetId) ?? null;

  const answer = (rec: Recommendation, decision: 'accepted' | 'dismissed') => {
    setNotice(null);
    respond.mutate(
      { id: rec.id, decision },
      {
        onSuccess: () =>
          setNotice(
            decision === 'accepted'
              ? `Te interesa ${rec.profile.displayName} · Esperando su respuesta. En la demo no hay respuesta de la otra persona.`
              : `Descartaste a ${rec.profile.displayName}. La encontrarás en Revisadas.`,
          ),
      },
    );
  };

  const tab = (value: Filter, label: string, count: number) => {
    const selected = filter === value;
    return (
      <Pressable
        key={value}
        accessibilityRole="tab"
        accessibilityLabel={`${label}, ${count}`}
        accessibilityState={{ selected }}
        onPress={() => setFilter(value)}
        style={[styles.segment, selected && styles.segmentSelected]}
      >
        <AppText variant="label" tone={selected ? 'onPrimary' : 'primary'}>
          {label} · {count}
        </AppText>
      </Pressable>
    );
  };

  let body;
  if (query.isPending) body = <SkeletonCard />;
  else if (query.isError) body = <ErrorState onRetry={() => void query.refetch()} />;
  else if (filter === 'reviewed') {
    body =
      reviewed.length === 0 ? (
        <EmptyState
          title="Aún no has revisado propuestas"
          message="Las que aceptes o descartes aparecerán aquí."
          actionLabel="Ver nuevas"
          onAction={() => setFilter('new')}
        />
      ) : (
        <View style={styles.list}>
          {reviewed.map((r) => (
            <ReviewedRow
              key={r.id}
              recommendation={r}
              busy={respond.isPending}
              onOpenProfile={() => setSheetId(r.id)}
              onAccept={() => answer(r, 'accepted')}
            />
          ))}
        </View>
      );
  } else if (pending.length === 0) {
    body = (
      <EmptyState
        title="Estás al día"
        message="No tienes propuestas nuevas por ahora. Cuando la comunidad proponga a alguien más, lo verás aquí."
        actionLabel={reviewed.length > 0 ? 'Ver revisadas' : undefined}
        onAction={reviewed.length > 0 ? () => setFilter('reviewed') : undefined}
      />
    );
  } else {
    const rec = pending[current]!;
    body = (
      <View style={styles.list}>
        <RecommendationCard
          key={rec.id}
          recommendation={rec}
          onOpenProfile={() => setSheetId(rec.id)}
        />
        <View style={styles.pager}>
          <IconButton
            icon="chevron-back"
            label="Propuesta anterior"
            tone="neutral"
            disabled={current === 0}
            onPress={() => setIndex(current - 1)}
            testID="rec-prev"
          />
          <View style={styles.pagerMid}>
            <View style={styles.dots} accessibilityElementsHidden importantForAccessibility="no">
              {pending.map((p, i) => (
                <View key={p.id} style={[styles.dot, i === current && styles.dotActive]} />
              ))}
            </View>
            <AppText variant="caption" tone="muted" accessibilityLiveRegion="polite">
              Propuesta {current + 1} de {pending.length}
            </AppText>
          </View>
          <IconButton
            icon="chevron-forward"
            label="Propuesta siguiente"
            tone="neutral"
            disabled={current >= pending.length - 1}
            onPress={() => setIndex(current + 1)}
            testID="rec-next"
          />
        </View>
      </View>
    );
  }

  const sheetFooter =
    sheetRec?.status === 'pending' ? (
      <View style={styles.sheetActions}>
        <Button
          label="Me interesa"
          variant="accent"
          icon="checkmark"
          disabled={respond.isPending}
          style={styles.flex}
          onPress={() => {
            answer(sheetRec, 'accepted');
            setSheetId(null);
          }}
        />
        <Button
          label="Descartar"
          variant="ghost"
          disabled={respond.isPending}
          style={styles.flex}
          onPress={() => {
            answer(sheetRec, 'dismissed');
            setSheetId(null);
          }}
        />
      </View>
    ) : undefined;

  const footerRec =
    filter === 'new' && !query.isPending && !query.isError ? pending[current] : undefined;
  const footer = footerRec ? (
    <View style={styles.sheetActions} testID="rec-actions">
      <Button
        label="Descartar"
        variant="ghost"
        icon="close"
        disabled={respond.isPending}
        style={styles.flex}
        onPress={() => answer(footerRec, 'dismissed')}
      />
      <Button
        label="Me interesa"
        variant="accent"
        icon="checkmark"
        disabled={respond.isPending}
        style={styles.flex}
        onPress={() => answer(footerRec, 'accepted')}
      />
    </View>
  ) : undefined;

  return (
    <Screen header={<ScreenHeader title="Para ti" />} footer={footer}>
      <View style={styles.segmented} accessibilityRole="tablist">
        {tab('new', 'Nuevas', pending.length)}
        {tab('reviewed', 'Revisadas', reviewed.length)}
      </View>
      {notice ? (
        <View style={styles.notice} accessibilityRole="alert">
          <AppText variant="caption" tone="primary">
            {notice}
          </AppText>
        </View>
      ) : null}
      {respond.isError ? (
        <AppText variant="body" accessibilityRole="alert" style={styles.error}>
          No se pudo guardar tu respuesta. Inténtalo de nuevo.
        </AppText>
      ) : null}
      {body}
      <ProfileDetailSheet
        profile={sheetRec?.profile ?? null}
        visible={sheetRec != null}
        onClose={() => setSheetId(null)}
        context="Propuesta de la comunidad"
        footer={sheetFooter}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  list: { gap: spacing.lg },
  segmented: {
    flexDirection: 'row',
    backgroundColor: colors.primarySoft,
    borderRadius: radii.pill,
    padding: spacing.xs,
  },
  segment: {
    flex: 1,
    minHeight: MIN_TOUCH,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: radii.pill,
  },
  segmentSelected: { backgroundColor: colors.primary },
  notice: { backgroundColor: colors.primarySoft, borderRadius: radii.md, padding: spacing.md },
  error: { color: colors.danger },
  skeleton: {
    width: '100%',
    aspectRatio: 0.7,
    borderRadius: radii.lg,
    backgroundColor: colors.border,
  },
  pager: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  pagerMid: { alignItems: 'center', gap: spacing.xs },
  dots: { flexDirection: 'row', gap: spacing.xs },
  dot: { width: 8, height: 8, borderRadius: radii.pill, backgroundColor: colors.border },
  dotActive: { backgroundColor: colors.primary, width: 20 },
  sheetActions: { flexDirection: 'row', gap: spacing.sm, width: '100%' },
});
