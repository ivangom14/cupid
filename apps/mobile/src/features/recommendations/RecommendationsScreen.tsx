import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  AccessibilityInfo,
  Pressable,
  StyleSheet,
  useWindowDimensions,
  View,
  type LayoutChangeEvent,
} from 'react-native';
import { useRouter } from 'expo-router';
import { GestureDetector } from 'react-native-gesture-handler';
import Animated from 'react-native-reanimated';

import {
  AppText,
  Button,
  EmptyState,
  ErrorState,
  ProfileDetailSheet,
  Screen,
  ScreenHeader,
  prefetchPhoto,
} from '@/components';
import { colors, CONTENT_MAX_WIDTH, MIN_TOUCH, PHOTO_ASPECT, radii, spacing } from '@/design';
import type { Recommendation } from '@/domain';
import { ConnectionsError, type RecommendationEligibility } from '@/domain/connections';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { MatchMoment } from '@/features/connections/MatchMoment';
import { useCelebration } from '@/features/connections/useCelebration';
import { useConnectionsRepository } from '@/features/connections/hooks';
import { recommendationTarget } from '@/domain/safety';
import { SafetyMenu } from '@/features/safety/SafetyMenu';
import { haptic, swipeTouchAction, useSwipeCard, type SwipeDirection } from '@/lib';

import {
  sortBySupport,
  useRecommendationsView,
  useRespond,
  type RecommendationDecision,
} from './hooks';
import { RecommendationCard } from './RecommendationCard';
import { ReviewedRow } from './ReviewedRow';

type Filter = 'new' | 'reviewed';

const NOTICE_MS = 7000;

/** Estados naturales de «Para ti» cuando la persona aún no recibe propuestas (nunca tecnicismos). */
const ELIGIBILITY_COPY: Record<
  Exclude<RecommendationEligibility, 'ready'>,
  { title: string; message: string; action: string }
> = {
  not_seeking: {
    title: 'Activa «Busco pareja» para recibir propuestas',
    message:
      'Ahora mismo no apareces como candidato, así que la comunidad no puede proponerte a nadie.',
    action: 'Ir a mi perfil',
  },
  profile_incomplete: {
    title: 'Completa tu perfil para recibir propuestas',
    message: 'Con tu perfil completo la comunidad podrá proponerte personas que encajen contigo.',
    action: 'Completar mi perfil',
  },
  consent_required: {
    title: 'Falta tu consentimiento para recibir propuestas',
    message: 'Sin él no podemos buscar personas para ti. Puedes darlo desde tu perfil.',
    action: 'Ir a mi perfil',
  },
  restricted: {
    title: 'Ahora mismo no puedes recibir propuestas',
    message:
      'Tu cuenta tiene limitada esta función. Puedes consultar tus medidas y, si quieres, apelar.',
    action: 'Ver mis medidas',
  },
};

/** Texto de aviso (y qué hacer) ante un fallo al decidir; nunca el texto del servidor. */
function describeFailure(error: unknown): { text: string; refetch: boolean; matchId?: string } {
  if (error instanceof ConnectionsError) {
    switch (error.code) {
      case 'recommendation_expired':
      case 'recommendation_unavailable':
      case 'recommendation_not_found':
        return { text: 'Esta propuesta ya no está disponible.', refetch: true };
      case 'decision_conflict':
        return {
          text: 'Ya habías respondido a esta propuesta. Deshazlo primero si quieres cambiarlo.',
          refetch: true,
        };
      case 'undo_not_allowed':
        return { text: 'Ya no se puede deshacer esa decisión.', refetch: true };
      case 'already_matched':
        return { text: 'Ya habéis conectado.', refetch: true, matchId: error.matchId ?? undefined };
      case 'seeking_required':
        return { text: 'Activa «Busco pareja» para responder a las propuestas.', refetch: true };
      case 'rate_limited':
        return {
          text: 'Vas muy deprisa. Espera unos segundos e inténtalo de nuevo.',
          refetch: false,
        };
      default:
        break;
    }
  }
  const offline = error instanceof ConnectionError;
  return {
    text: offline
      ? 'Sin conexión con el servidor. Inténtalo de nuevo.'
      : 'No se pudo guardar tu respuesta. Inténtalo de nuevo.',
    refetch: false,
  };
}

interface Notice {
  text: string;
  /** Propuesta a la que «Deshacer» devuelve a Nuevas. */
  undoId?: string;
}

const announce = (text: string) => {
  try {
    AccessibilityInfo.announceForAccessibility(text);
  } catch {
    // Opcional: no todas las plataformas lo soportan.
  }
};

function SkeletonCard() {
  return (
    <View
      style={styles.skeleton}
      accessibilityRole="progressbar"
      accessibilityLabel="Cargando propuestas…"
    />
  );
}

export function RecommendationsScreen({ active = true }: { active?: boolean } = {}) {
  const query = useRecommendationsView();
  const respond = useRespond();
  const router = useRouter();
  const connections = useConnectionsRepository();
  const celebration = useCelebration({ active, pending: query.pendingCelebrations });
  const showMatch = celebration.show;
  const { width: windowWidth } = useWindowDimensions();
  const [cardW, setCardW] = useState(
    () => Math.min(windowWidth, CONTENT_MAX_WIDTH) - spacing.lg * 2,
  );
  const [filter, setFilter] = useState<Filter>('new');
  // Mayor altura visible observada (sin el aviso de deshacer, que solo la reduce temporalmente).
  const [viewportH, setViewportH] = useState(0);
  const [cardTop, setCardTop] = useState(0);
  const [sheetId, setSheetId] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const busy = useRef(false);
  /** true mientras se espera a que la tarjeta nueva se monte para hacerla aparecer. */
  const revealNext = useRef(false);
  const noticeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const server = query.server;
  const all = query.items;
  const pending = useMemo(() => sortBySupport(all.filter((r) => r.status === 'pending')), [all]);
  const reviewed = useMemo(() => all.filter((r) => r.status !== 'pending'), [all]);
  const current = pending[0];
  const sheetRec = all.find((r) => r.id === sheetId) ?? null;

  const showNotice = useCallback((next: Notice) => {
    setNotice(next);
    announce(next.text);
    if (noticeTimer.current) clearTimeout(noticeTimer.current);
    noticeTimer.current = setTimeout(() => setNotice(null), NOTICE_MS);
  }, []);
  useEffect(
    () => () => {
      if (noticeTimer.current) clearTimeout(noticeTimer.current);
    },
    [],
  );

  const commitRef = useRef<(direction: SwipeDirection) => Promise<void>>(async () => undefined);
  const swipe = useSwipeCard({
    width: cardW,
    onSwipe: (d) => void commitRef.current(d),
    testID: 'recommendation-swipe-pan',
  });
  const { animateOut, enter, hide } = swipe;
  const mutateAsync = respond.mutateAsync;
  const refetchFeed = query.refetch;

  /** Aplica una decisión con bloqueo síncrono: gesto, botones y hoja pasan siempre por aquí. */
  const decide = useCallback(
    async (rec: Recommendation, decision: RecommendationDecision, animate: boolean) => {
      if (busy.current) return;
      busy.current = true;
      const isCurrent = pending[0]?.id === rec.id;
      try {
        if (decision === 'accepted' || decision === 'dismissed') {
          haptic(decision === 'accepted' ? 'success' : 'light');
          if (isCurrent && animate) {
            await new Promise<void>((resolve) =>
              animateOut(decision === 'accepted' ? 'right' : 'left', resolve),
            );
          }
        } else {
          haptic('selection');
          if (isCurrent) hide();
        }
        if (isCurrent || decision === 'pending') revealNext.current = true;
        const { receipt } = await mutateAsync({ id: rec.id, decision });
        const name = rec.profile.displayName;
        if (receipt?.matchId) {
          // Solo si el servidor creó el match hay celebración.
          setNotice(null);
          showMatch(receipt.matchId);
        } else if (decision === 'accepted') {
          showNotice({
            text: server
              ? `Te interesa ${name} · Le avisaremos si también le interesas`
              : `Te interesa ${name} · Esperando su respuesta`,
            undoId: rec.id,
          });
        } else if (decision === 'dismissed') {
          showNotice({ text: `${name} pasa a Revisadas`, undoId: rec.id });
        } else {
          showNotice({ text: `${name} vuelve a Nuevas` });
        }
      } catch (error) {
        revealNext.current = false;
        enter();
        if (!(error instanceof ScopeDisposedError)) {
          const failure = describeFailure(error);
          if (failure.matchId) showMatch(failure.matchId);
          else showNotice({ text: failure.text });
          if (failure.refetch) refetchFeed();
        }
      } finally {
        busy.current = false;
      }
    },
    [animateOut, enter, hide, mutateAsync, pending, refetchFeed, server, showMatch, showNotice],
  );
  useEffect(() => {
    commitRef.current = async (direction) => {
      if (filter !== 'new' || sheetId || !current) return;
      await decide(current, direction === 'right' ? 'accepted' : 'dismissed', true);
    };
  }, [current, decide, filter, sheetId]);

  const undo = (id: string) => {
    const rec = all.find((r) => r.id === id);
    if (!rec) return;
    setNotice(null);
    void decide(rec, 'pending', false);
  };

  const currentId = current?.id;
  // Cuentas: el servidor registra (solo métricas) que la propuesta se mostró de verdad.
  const viewed = useRef(new Set<string>());
  useEffect(() => {
    if (!connections || !currentId || !active || viewed.current.has(currentId)) return;
    viewed.current.add(currentId);
    connections.confirmView(currentId).catch(() => undefined);
  }, [connections, currentId, active]);
  // Precarga de las fotos de las dos siguientes propuestas.
  const nextPhotos = [pending[1]?.profile.photos[0], pending[2]?.profile.photos[0]];
  useEffect(() => {
    for (const photo of nextPhotos) prefetchPhoto(photo);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pending[1]?.id, pending[2]?.id]);
  // Al volver a «Para ti» se actualiza el feed (nuevas propuestas, caducidades, celebraciones).
  const wasActive = useRef(active);
  useEffect(() => {
    if (server && active && !wasActive.current) refetchFeed();
    wasActive.current = active;
  }, [active, server, refetchFeed]);
  useLayoutEffect(() => {
    if (!revealNext.current) return;
    revealNext.current = false;
    enter();
  }, [currentId, enter]);

  const onLayout = (e: LayoutChangeEvent) => {
    const { width, y } = e.nativeEvent.layout;
    const w = Math.round(width);
    if (w > 0 && w !== cardW) setCardW(w);
    if (Math.round(y) !== cardTop) setCardTop(Math.round(y));
  };
  const onViewportHeight = (h: number) => setViewportH((prev) => Math.max(prev, Math.round(h)));
  // Foto 4:5 como máximo, pero dejando visible el inicio de los motivos («En común» + 1 línea).
  const photoHeight =
    viewportH > 0 && cardW > 0
      ? Math.round(
          Math.max(
            cardW * PHOTO_MIN_RATIO,
            Math.min(cardW / PHOTO_ASPECT, viewportH - cardTop - REASONS_PEEK),
          ),
        )
      : undefined;

  const openProfile = (rec: Recommendation) => {
    if (swipe.wasDragged() || busy.current) return;
    setSheetId(rec.id);
  };

  const tab = (value: Filter, label: string, count: number) => {
    const selected = filter === value;
    return (
      <Pressable
        key={value}
        accessibilityRole="tab"
        accessibilityLabel={`${label}, ${count}`}
        aria-selected={selected}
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
  else if (server && query.eligibility !== 'ready') {
    const copy = ELIGIBILITY_COPY[query.eligibility];
    body = (
      <EmptyState
        title={copy.title}
        message={copy.message}
        actionLabel={copy.action}
        onAction={() =>
          router.push(query.eligibility === 'restricted' ? '/safety/measures' : '/profile')
        }
      />
    );
  } else if (filter === 'reviewed') {
    body =
      reviewed.length === 0 ? (
        <EmptyState
          title="Aún no has revisado propuestas"
          message="Las que descartes o en las que muestres interés aparecerán aquí."
          actionLabel="Ver nuevas"
          onAction={() => setFilter('new')}
        />
      ) : (
        <View>
          {reviewed.map((r) => (
            <ReviewedRow
              key={r.id}
              recommendation={r}
              busy={respond.isPending}
              onOpenProfile={() => setSheetId(r.id)}
              onAccept={() => void decide(r, 'accepted', false)}
              onRecover={() => void decide(r, 'pending', false)}
              onWithdraw={() => void decide(r, 'pending', false)}
            />
          ))}
        </View>
      );
  } else if (!current && server && all.length === 0) {
    body = (
      <EmptyState
        title="Los Cupidos están descubriendo nuevas conexiones para ti"
        message="Cuando la comunidad os vea encajar a ti y a otra persona, te lo propondremos aquí."
        actionLabel="Comprobar de nuevo"
        onAction={() => void query.refetch()}
      />
    );
  } else if (!current) {
    body = (
      <EmptyState
        title="Estás al día"
        message="No hay propuestas nuevas por ahora. Cuando la comunidad proponga a alguien más, lo verás aquí."
        actionLabel={reviewed.length > 0 ? 'Ver revisadas' : undefined}
        onAction={reviewed.length > 0 ? () => setFilter('reviewed') : undefined}
      />
    );
  } else {
    body = (
      <View onLayout={onLayout}>
        <GestureDetector gesture={swipe.pan}>
          <Animated.View style={[swipe.cardStyle, swipeTouchAction]} testID="rec-swipe-card">
            <RecommendationCard
              key={current.id}
              recommendation={current}
              onOpenProfile={() => openProfile(current)}
              rightStampStyle={swipe.rightStamp}
              leftStampStyle={swipe.leftStamp}
              photoHeight={photoHeight}
            />
          </Animated.View>
        </GestureDetector>
      </View>
    );
  }

  const sheetReal = sheetRec?.origin === 'community';
  const sheetRevert = sheetRec?.controls
    ? sheetRec.controls.canUndo || sheetRec.controls.canRecover
    : false;
  const sheetFooter =
    sheetRec && sheetReal && sheetRec.status !== 'pending' ? (
      // Cuentas: lo que se puede deshacer lo decide el servidor.
      sheetRec.status === 'accepted' && sheetRec.controls?.canWithdraw ? (
        <Button
          label="Retirar interés"
          variant="soft"
          disabled={respond.isPending}
          onPress={() => {
            setSheetId(null);
            void decide(sheetRec, 'pending', false);
          }}
        />
      ) : sheetRec.status === 'dismissed' && sheetRevert ? (
        <Button
          label="Recuperar"
          variant="soft"
          icon="arrow-undo"
          disabled={respond.isPending}
          onPress={() => {
            setSheetId(null);
            void decide(sheetRec, 'pending', false);
          }}
        />
      ) : undefined
    ) : sheetRec && sheetRec.status !== 'accepted' ? (
      <View style={styles.actions}>
        <Button
          label={sheetRec.status === 'pending' ? 'Descartar' : 'Recuperar'}
          variant="ghost"
          icon={sheetRec.status === 'pending' ? 'close' : 'arrow-undo'}
          disabled={respond.isPending}
          style={styles.flex}
          onPress={() => {
            setSheetId(null);
            void decide(sheetRec, sheetRec.status === 'pending' ? 'dismissed' : 'pending', false);
          }}
        />
        <Button
          label="Me interesa"
          variant="accent"
          icon="checkmark"
          disabled={respond.isPending}
          style={styles.flex}
          onPress={() => {
            setSheetId(null);
            void decide(sheetRec, 'accepted', false);
          }}
        />
      </View>
    ) : undefined;

  const showActions = filter === 'new' && !query.isPending && !query.isError && current != null;
  const undoRec = notice?.undoId ? all.find((r) => r.id === notice.undoId) : undefined;
  // Cuentas: «Deshacer» solo si el servidor lo permite (última decisión, dentro de la ventana).
  const showUndo = undoRec !== undefined && (undoRec.controls ? undoRec.controls.canUndo : true);
  const footer =
    notice || showActions ? (
      <>
        {notice ? (
          <View style={styles.notice} accessibilityRole="alert" testID="rec-notice">
            <AppText variant="label" tone="primary" style={styles.flex}>
              {notice.text}
            </AppText>
            {showUndo ? (
              <Button
                label="Deshacer"
                variant="soft"
                icon="arrow-undo"
                disabled={respond.isPending}
                onPress={() => undo(notice!.undoId!)}
              />
            ) : null}
          </View>
        ) : null}
        {showActions ? (
          <View style={styles.actions} testID="rec-actions">
            <Button
              label="Descartar"
              variant="ghost"
              icon="close"
              style={styles.flex}
              onPress={() => void decide(current, 'dismissed', true)}
            />
            <Button
              label="Me interesa"
              variant="accent"
              icon="checkmark"
              style={styles.flex}
              onPress={() => void decide(current, 'accepted', true)}
            />
          </View>
        ) : null}
      </>
    ) : undefined;

  return (
    <Screen
      header={
        <ScreenHeader
          title="Para ti"
          right={
            <SafetyMenu
              targets={
                current && !query.isPending
                  ? [recommendationTarget(current.id, current.profile.displayName)]
                  : []
              }
              label="Más opciones de la propuesta"
              testID="rec-safety-menu"
            />
          }
        />
      }
      footer={footer}
      onViewportHeight={onViewportHeight}
    >
      <View style={styles.segmented} accessibilityRole="tablist">
        {tab('new', 'Nuevas', pending.length)}
        {tab('reviewed', 'Revisadas', reviewed.length)}
      </View>
      {body}
      {celebration.matchId ? (
        <MatchMoment
          matchId={celebration.matchId}
          onCelebrated={celebration.celebrated}
          onClose={celebration.dismiss}
          onViewConnection={(id) => {
            celebration.dismiss();
            router.push(`/connections/${id}`);
          }}
        />
      ) : null}
      <ProfileDetailSheet
        profile={sheetRec?.profile ?? null}
        visible={sheetRec != null}
        onClose={() => setSheetId(null)}
        context="Propuesta de la comunidad"
        showDistance={!sheetReal}
        footer={sheetFooter}
        headerAction={
          sheetRec ? (
            <SafetyMenu
              targets={[recommendationTarget(sheetRec.id, sheetRec.profile.displayName)]}
              label="Más opciones del perfil"
              testID="rec-detail-safety-menu"
              onFinished={() => setSheetId(null)}
            />
          ) : undefined
        }
      />
    </Screen>
  );
}

/** Altura mínima de la foto respecto a su ancho (pantallas muy bajas: se hace scroll). */
const PHOTO_MIN_RATIO = 0.75;
/** Espacio bajo la foto que debe verse sin scroll: separación + «En común» + un motivo. */
const REASONS_PEEK = spacing.lg * 2 + MIN_TOUCH * 1.5;

const styles = StyleSheet.create({
  flex: { flex: 1 },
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
  skeleton: {
    width: '100%',
    aspectRatio: PHOTO_ASPECT,
    borderRadius: radii.lg,
    backgroundColor: colors.border,
  },
  notice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    backgroundColor: colors.primarySoft,
    borderRadius: radii.md,
    paddingVertical: spacing.xs,
    paddingLeft: spacing.md,
    paddingRight: spacing.xs,
  },
  actions: { flexDirection: 'row', gap: spacing.sm, width: '100%' },
});
