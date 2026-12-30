import { router } from 'expo-router';
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  AccessibilityInfo,
  Platform,
  RefreshControl,
  ScrollView,
  StyleSheet,
  useWindowDimensions,
  View,
  type LayoutChangeEvent,
} from 'react-native';
import { GestureDetector } from 'react-native-gesture-handler';
import Animated from 'react-native-reanimated';

import {
  AppText,
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  ProfileDetailSheet,
  Screen,
} from '@/components';
import { colors, motion, radii, spacing } from '@/design';
import { VERDICT_LABELS, type EvaluationVerdict, type PublicProfile } from '@/domain';
import { pairMemberTarget } from '@/domain/safety';
import { NotificationBell } from '@/features/notifications/NotificationBell';
import { SafetyMenu } from '@/features/safety/SafetyMenu';
import { haptic, swipeTouchAction, useSwipeCard } from '@/lib';

import { ActionBar } from './ActionBar';
import { FlechazoMoment, type MomentRequest } from './FlechazoMoment';
import { PairCard } from './PairCard';
import type { DeckAction } from './deckReducer';
import { useQuip } from './hooks';
import { useAssignmentDeck } from './useAssignmentDeck';

const DECK_PAD_TOP = spacing.xs;
const DECK_PAD_BOTTOM = spacing.sm;
const DECK_PAD_X = spacing.md;

export const SAVING_LABEL = 'Guardando…';
export const SAVE_FAILED_NOTICE = 'No se ha podido guardar tu evaluación';
export const RATE_LIMITED_NOTICE = 'Vas muy rápido. Espera unos segundos y reintenta.';
export const DAILY_LIMIT_TITLE = 'Has llegado al límite de evaluaciones de hoy. Vuelve mañana.';
export const ALL_DONE_TITLE = 'Has evaluado todas las parejas disponibles por ahora';
export const ALL_DONE_MESSAGE =
  'Buscamos parejas nuevas cada minuto. Desliza hacia abajo o pulsa el botón para buscar ahora.';
export const RECHECK_LABEL = 'Buscar parejas';

/** Teclas sueltas en web: → ¡Flechazo!, ← No encajan. */
const KEY_ACTIONS: Record<string, EvaluationVerdict> = {
  ArrowRight: 'fit',
  ArrowLeft: 'no_fit',
};

const announce = (text: string) => {
  try {
    AccessibilityInfo.announceForAccessibility(text);
  } catch {
    // Opcional: no todas las plataformas lo soportan.
  }
};

/**
 * Cupido en cuentas (Fase 6): las parejas que el servidor asigna a esta persona, que decide con
 * gesto o botones («¡Flechazo!» / «No encajan», definitivo y sin deshacer). El avance es inmediato:
 * el envío se confirma después en segundo plano y los contadores solo cambian con la respuesta del
 * servidor. Un «¡Flechazo!» nunca es un match. Nunca usa datos de la demo.
 */
export function AssignmentScreen({ active = true }: { active?: boolean }) {
  const deck = useAssignmentDeck(active);
  const { width: windowWidth } = useWindowDimensions();
  const [cardW, setCardW] = useState(() => Math.min(windowWidth - DECK_PAD_X * 2, 448));
  const [areaH, setAreaH] = useState(0);
  const [sheetProfile, setSheetProfile] = useState<PublicProfile | null>(null);
  /** Voto pedido desde la ficha: se registra cuando la ficha ya se ha cerrado. */
  const pendingVote = useRef<DeckAction | null>(null);
  const [moment, setMoment] = useState<MomentRequest | null>(null);
  const [safetyOpen, setSafetyOpen] = useState(false);
  const momentSeq = useRef(0);
  const busy = useRef(false);
  /** true tras avanzar: la tarjeta nueva aparece al instante cuando React la monte. */
  const revealNext = useRef(false);

  const commitRef = useRef<(action: DeckAction, fromX?: number) => Promise<void>>(
    async () => undefined,
  );
  const swipe = useSwipeCard({
    width: cardW,
    onSwipe: (direction) =>
      void commitRef.current(
        direction === 'right' ? 'fit' : 'no_fit',
        (direction === 'right' ? 1 : -1) * cardW * motion.swipe.thresholdRatio,
      ),
    testID: 'cupid-swipe-pan',
  });
  const { animateOut, enter, hide } = swipe;
  const { current, status, evaluate } = deck;
  // La de la pareja siguiente se pide ya (precarga), junto a la tarjeta que se ve debajo.
  const quip = useQuip(current);
  const nextQuip = useQuip(deck.next);

  /** Punto único de entrada: gesto, botones y teclado terminan aquí. Una operación por tarjeta. */
  const commit = useCallback(
    async (action: DeckAction, fromX = 0) => {
      if (busy.current || status !== 'ready' || sheetProfile || safetyOpen || !current) return;
      busy.current = true;
      let advanced = false;
      try {
        if (action === 'fit') {
          // La pareja que se va se anima como instantánea: el envío no espera a la animación.
          momentSeq.current += 1;
          setMoment({ id: momentSeq.current, pair: current, quip, fromX: Math.max(0, fromX) });
          hide();
        } else {
          await new Promise<void>((resolve) => animateOut('left', resolve));
        }
        if (evaluate(action) === 'accepted') {
          advanced = true;
          haptic(action === 'fit' ? 'success' : 'light');
          announce(`${VERDICT_LABELS[action]}: enviado`);
        } else {
          setMoment(null);
        }
      } finally {
        if (advanced) revealNext.current = true;
        else enter();
        busy.current = false;
      }
    },
    [animateOut, current, enter, evaluate, hide, quip, safetyOpen, sheetProfile, status],
  );
  useEffect(() => {
    commitRef.current = commit;
  }, [commit]);
  useEffect(() => {
    const vote = pendingVote.current;
    if (sheetProfile || !vote) return;
    pendingVote.current = null;
    void commitRef.current(vote);
  }, [sheetProfile]);

  const sheetOpen = sheetProfile !== null || safetyOpen;
  useEffect(() => {
    if (Platform.OS !== 'web' || !active || sheetOpen || typeof document === 'undefined') return;
    const onKey = (e: KeyboardEvent) => {
      if (e.altKey || e.repeat || e.ctrlKey || e.metaKey) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      const mapped = KEY_ACTIONS[e.key];
      if (!mapped) return;
      e.preventDefault();
      void commitRef.current(mapped);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [active, sheetOpen]);

  const openProfile = useCallback(
    (profile: PublicProfile) => {
      if (swipe.wasDragged() || busy.current) return;
      setSheetProfile(profile);
    },
    [swipe],
  );

  const onLayout = (e: LayoutChangeEvent) => {
    const w = Math.round(e.nativeEvent.layout.width);
    if (w > 0 && w !== cardW) setCardW(w);
  };
  const onAreaLayout = (e: LayoutChangeEvent) => {
    const h = Math.round(e.nativeEvent.layout.height);
    if (h > 0 && h !== areaH) setAreaH(h);
  };
  const cardH = areaH > 0 ? areaH - (DECK_PAD_TOP + DECK_PAD_BOTTOM) : undefined;

  const currentId = current?.assignmentId;
  useLayoutEffect(() => {
    if (!revealNext.current) return;
    revealNext.current = false;
    enter(true);
  }, [currentId, enter]);

  let body;
  if (status === 'loading') {
    body = <LoadingState label="Buscando parejas para ti…" />;
  } else if (status === 'error') {
    body = <ErrorState onRetry={deck.retry} message={deck.errorMessage} />;
  } else if (status === 'restricted') {
    body = (
      <EmptyState
        title="Cupido no está disponible ahora mismo"
        message="Tu cuenta tiene limitada esta función. Puedes consultar tus medidas y, si quieres, apelar."
        actionLabel="Ver mis medidas"
        onAction={() => router.push('/safety/measures')}
      />
    );
  } else if (status === 'no_role') {
    body = (
      <EmptyState
        title="Cupido no está activado en tu cuenta"
        message="Activa el rol de Cupido en tu perfil y completa tus datos para recibir parejas que valorar."
      />
    );
  } else if (status === 'daily_limit') {
    body = <EmptyState title={DAILY_LIMIT_TITLE} />;
  } else if (status === 'empty' || !current) {
    body = (
      <EmptyState
        title={ALL_DONE_TITLE}
        message={ALL_DONE_MESSAGE}
        actionLabel={RECHECK_LABEL}
        onAction={() => void deck.recheck()}
      />
    );
  } else {
    body = (
      <View style={styles.stack} onLayout={onLayout}>
        {deck.next ? (
          <Animated.View
            style={[styles.nextCard, swipe.underStyle]}
            pointerEvents="none"
            aria-hidden
            accessibilityElementsHidden
            importantForAccessibility="no-hide-descendants"
            testID="next-pair-preview"
          >
            <PairCard pair={deck.next} width={cardW} availableHeight={cardH} quip={nextQuip} />
          </Animated.View>
        ) : null}
        <GestureDetector gesture={swipe.pan}>
          <Animated.View
            style={[swipe.cardStyle, swipeTouchAction]}
            testID="swipe-card"
            accessibilityLabel={`Pareja: ${current.first.displayName} y ${current.second.displayName}`}
          >
            <PairCard
              key={current.assignmentId}
              pair={current}
              quip={quip}
              width={cardW}
              availableHeight={cardH}
              onOpenProfile={openProfile}
              fitStampStyle={swipe.rightStamp}
              noFitStampStyle={swipe.leftStamp}
              voting
            />
          </Animated.View>
        </GestureDetector>
      </View>
    );
  }

  const footer = status === 'ready' ? <ActionBar onDecide={(a) => void commit(a)} /> : undefined;

  const header = (
    <View style={styles.header}>
      <AppText variant="h2" accessibilityRole="header">
        Cupido
      </AppText>
      <View style={styles.headerEnd}>
        {deck.saving ? (
          <View accessibilityLiveRegion="polite" testID="saving-indicator">
            <AppText variant="caption" tone="muted">
              {SAVING_LABEL}
            </AppText>
          </View>
        ) : null}
        <SafetyMenu
          targets={
            status === 'ready' && current
              ? [
                  pairMemberTarget(current.assignmentId, 'a', current.first.displayName),
                  pairMemberTarget(current.assignmentId, 'b', current.second.displayName),
                ]
              : []
          }
          label="Más opciones de la pareja"
          testID="pair-safety-menu"
          onOpenChange={setSafetyOpen}
        />
        <NotificationBell />
      </View>
    </View>
  );

  const failedText =
    deck.failed?.reason === 'rate_limited' ? RATE_LIMITED_NOTICE : SAVE_FAILED_NOTICE;

  return (
    <Screen
      scroll={false}
      padded={false}
      header={header}
      footer={footer}
      contentStyle={styles.screen}
    >
      {deck.failed ? (
        <View
          style={[styles.banner, styles.bannerError]}
          accessibilityRole="alert"
          accessibilityLiveRegion="assertive"
          testID="save-failed"
        >
          <AppText variant="label" tone="onStrong">
            {failedText}
          </AppText>
          <Button
            label="Reintentar"
            variant="secondary"
            icon="refresh"
            onPress={deck.retryFailed}
          />
        </View>
      ) : deck.notice ? (
        <View
          style={[styles.banner, styles.bannerInfo]}
          accessibilityRole="alert"
          accessibilityLiveRegion="assertive"
        >
          <AppText variant="label" tone="onPrimary">
            {deck.notice}
          </AppText>
        </View>
      ) : deck.feedback ? (
        <View
          style={[styles.banner, styles.bannerInfo]}
          accessibilityRole="alert"
          accessibilityLiveRegion="polite"
          testID="saved-feedback"
        >
          <AppText variant="label" tone="onPrimary">
            {deck.feedback}
          </AppText>
        </View>
      ) : null}
      <View style={styles.flex}>
        <ScrollView
          style={styles.flex}
          contentContainerStyle={styles.deckContent}
          showsVerticalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
          onLayout={onAreaLayout}
          testID="deck-scroll"
          refreshControl={
            status === 'empty' ? (
              <RefreshControl
                refreshing={deck.checking}
                onRefresh={() => void deck.recheck()}
                tintColor={colors.primary}
                colors={[colors.primary]}
              />
            ) : undefined
          }
        >
          {body}
          <View style={styles.momentLayer} pointerEvents="none">
            <FlechazoMoment
              moment={moment}
              cardWidth={cardW}
              cardHeight={cardH}
              onDone={(id) => setMoment((m) => (m?.id === id ? null : m))}
            />
          </View>
        </ScrollView>
      </View>
      <ProfileDetailSheet
        profile={sheetProfile}
        visible={sheetOpen}
        onClose={() => setSheetProfile(null)}
        context="Parte de la pareja que estás valorando"
        pair={current ?? undefined}
        onSelectProfile={setSheetProfile}
        footer={
          current && status === 'ready' ? (
            <View style={styles.sheetFooter}>
              <AppText variant="caption" tone="subtle" style={styles.sheetHint}>
                Valoras a la pareja, no a la persona
              </AppText>
              <ActionBar
                onDecide={(a) => {
                  // El voto se registra tras cerrar la ficha (la baraja no vota con la ficha abierta).
                  pendingVote.current = a;
                  setSheetProfile(null);
                }}
              />
            </View>
          ) : undefined
        }
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  sheetFooter: { gap: spacing.sm },
  sheetHint: { textAlign: 'center' },
  screen: { paddingBottom: 0 },
  headerEnd: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  banner: {
    marginHorizontal: spacing.lg,
    marginBottom: spacing.sm,
    padding: spacing.md,
    borderRadius: radii.md,
    gap: spacing.sm,
  },
  bannerInfo: { backgroundColor: colors.primary },
  bannerError: { backgroundColor: colors.danger },
  deckContent: {
    flexGrow: 1,
    paddingHorizontal: DECK_PAD_X,
    paddingTop: DECK_PAD_TOP,
    paddingBottom: DECK_PAD_BOTTOM,
  },
  stack: {},
  /** Capa de la animación: sobre la baraja, con los mismos márgenes que la tarjeta. */
  momentLayer: {
    position: 'absolute',
    top: DECK_PAD_TOP,
    left: DECK_PAD_X,
    right: DECK_PAD_X,
  },
  /**
   * La pareja siguiente, real, justo debajo: al salir la tarjeta se ve sin hueco vacío. Solo se
   * hace visible cuando la actual se mueve (`swipe.underStyle`), para que no asome por detrás.
   */
  nextCard: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    overflow: 'hidden',
    borderRadius: radii.lg,
  },
});
