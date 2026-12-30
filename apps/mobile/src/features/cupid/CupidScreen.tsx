import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  AccessibilityInfo,
  Platform,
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
  DemoBadge,
  EmptyState,
  ErrorState,
  FlechazoMark,
  LoadingState,
  ProfileDetailSheet,
  Screen,
} from '@/components';
import { colors, motion, radii, spacing } from '@/design';
import { VERDICT_LABELS, type EvaluationVerdict, type PublicProfile } from '@/domain';
import { pairMemberTarget } from '@/domain/safety';
import { SafetyMenu } from '@/features/safety/SafetyMenu';
import { haptic, swipeTouchAction, useSwipeCard } from '@/lib';
import { useIsServerSource } from '@/features/profile-editor/hooks';
import { useSession } from '@/session/SessionProvider';

import { ActionBar } from './ActionBar';
import { AssignmentScreen } from './AssignmentScreen';
import { DeckSummary } from './DeckSummary';
import { FlechazoMoment, type MomentRequest } from './FlechazoMoment';
import { PairCard } from './PairCard';
import type { DeckAction } from './deckReducer';
import { useEvaluationDeck } from './useEvaluationDeck';

const TOAST_MS = 3500;
const COUNTER_MARK = 18;
/** Teclas sueltas: → ¡Flechazo!, ← No encajan. Con Ctrl/Cmd/Alt se deja actuar al navegador. */
const KEY_ACTIONS: Record<string, EvaluationVerdict> = {
  ArrowRight: 'fit',
  ArrowLeft: 'no_fit',
};
/** Márgenes verticales del contenedor de la baraja (arriba, abajo). */
const DECK_PAD_TOP = spacing.xs;
const DECK_PAD_BOTTOM = spacing.sm;
const DECK_PAD_X = spacing.md;

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

const announce = (text: string) => {
  try {
    AccessibilityInfo.announceForAccessibility(text);
  } catch {
    // Opcional: no todas las plataformas lo soportan.
  }
};

interface Props {
  /** false cuando la pestaña no está en primer plano: desactiva los atajos de teclado. */
  active?: boolean;
}

/** Cuentas ⇒ asignaciones del servidor (sin votos todavía); demo ⇒ baraja local de siempre. */
export function CupidScreen({ active = true }: Props) {
  const server = useIsServerSource();
  return server ? <AssignmentScreen active={active} /> : <DemoCupidScreen active={active} />;
}

function DemoCupidScreen({ active = true }: Props) {
  const deck = useEvaluationDeck();
  const server = useIsServerSource();
  const { activity } = useSession();
  const { width: windowWidth } = useWindowDimensions();
  const [cardW, setCardW] = useState(() => Math.min(windowWidth - DECK_PAD_X * 2, 448));
  const [sheetProfile, setSheetProfile] = useState<PublicProfile | null>(null);
  /** Voto pedido desde la ficha: se registra cuando la ficha ya se ha cerrado. */
  const pendingVote = useRef<DeckAction | null>(null);
  const [areaH, setAreaH] = useState(0);
  const [moment, setMoment] = useState<MomentRequest | null>(null);
  const [safetyOpen, setSafetyOpen] = useState(false);
  const momentSeq = useRef(0);
  const [toast, setToast] = useState<string | null>(null);
  const busy = useRef(false);
  /** true tras avanzar: la tarjeta nueva aparece al instante cuando React la monte (ya se veía debajo). */
  const revealNext = useRef(false);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const showToast = useCallback((text: string) => {
    setToast(text);
    announce(text);
    if (toastTimer.current) clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(null), TOAST_MS);
  }, []);
  useEffect(
    () => () => {
      if (toastTimer.current) clearTimeout(toastTimer.current);
    },
    [],
  );

  const commitRef = useRef<(action: DeckAction, fromX?: number) => Promise<void>>(
    async () => undefined,
  );
  const swipe = useSwipeCard({
    width: cardW,
    onSwipe: (direction) =>
      void commitRef.current(
        direction === 'right' ? 'fit' : 'no_fit',
        // La tarjeta ya iba arrastrada: la animación parte de ahí para no dar un salto.
        (direction === 'right' ? 1 : -1) * cardW * motion.swipe.thresholdRatio,
      ),
    testID: 'cupid-swipe-pan',
  });
  const { animateOut, enter, hide } = swipe;
  const { decide, status, current } = deck;

  /**
   * Punto único de entrada: gesto, botones y teclado terminan aquí y luego en `decide`.
   * ¡Flechazo!: la pareja que se va se anima como instantánea sin esperar; el voto se registra ya.
   */
  const commit = useCallback(
    async (action: DeckAction, fromX = 0) => {
      if (busy.current || status !== 'ready' || sheetProfile || safetyOpen) return;
      busy.current = true;
      let advanced = false;
      try {
        if (action === 'fit' && current) {
          momentSeq.current += 1;
          setMoment({ id: momentSeq.current, pair: current, fromX: Math.max(0, fromX) });
          hide();
        } else {
          await new Promise<void>((resolve) =>
            animateOut(action === 'fit' ? 'right' : 'left', resolve),
          );
        }
        const result = await decide(action);
        if (result === 'done') {
          advanced = true;
          haptic(action === 'fit' ? 'success' : 'light');
          announce(`${VERDICT_LABELS[action]}: registrado`);
        } else {
          setMoment(null);
          if (result === 'failed') {
            showToast('No se pudo guardar tu evaluación. Inténtalo de nuevo.');
          }
        }
      } finally {
        if (advanced) revealNext.current = true;
        else enter();
        busy.current = false;
      }
    },
    [animateOut, current, decide, enter, hide, safetyOpen, showToast, sheetProfile, status],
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
      if (e.altKey || e.repeat) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      if (e.ctrlKey || e.metaKey) return;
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
  /** Altura que la tarjeta puede ocupar sin desplazarse: la del contenedor medido menos sus márgenes. */
  const cardH = areaH > 0 ? areaH - (DECK_PAD_TOP + DECK_PAD_BOTTOM) : undefined;

  const currentId = current?.id;
  useLayoutEffect(() => {
    if (!revealNext.current) return;
    revealNext.current = false;
    enter(true);
  }, [currentId, enter]);

  let body;
  if (deck.status === 'loading') {
    body = <LoadingState label="Buscando parejas para evaluar…" />;
  } else if (deck.status === 'error') {
    body = <ErrorState onRetry={deck.refetch} />;
  } else if (server && !current && activity.evaluated === 0) {
    // Cuentas: aún no hay emparejamiento; un estado vacío natural, sin datos ficticios.
    body = (
      <EmptyState
        title="Todavía no hay parejas disponibles para evaluar"
        message="Cuando haya personas que conocer, aparecerán aquí para que les eches una mano."
      />
    );
  } else if (deck.status === 'done' || !current) {
    body = <DeckSummary activity={activity} onRestart={deck.restart} />;
  } else {
    body = (
      <>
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
              <PairCard pair={deck.next} width={cardW} availableHeight={cardH} />
            </Animated.View>
          ) : null}
          <GestureDetector gesture={swipe.pan}>
            <Animated.View
              style={[swipe.cardStyle, swipeTouchAction]}
              testID="swipe-card"
              accessibilityLabel={`Pareja: ${current.first.displayName} y ${current.second.displayName}`}
            >
              <PairCard
                key={current.id}
                pair={current}
                width={cardW}
                availableHeight={cardH}
                onOpenProfile={openProfile}
                fitStampStyle={swipe.rightStamp}
                noFitStampStyle={swipe.leftStamp}
              />
            </Animated.View>
          </GestureDetector>
        </View>
      </>
    );
  }

  const showBar = deck.status === 'ready';
  const counterText = `${plural(activity.evaluated, 'evaluada', 'evaluadas')} · ${plural(activity.fit, 'flechazo', 'flechazos')}`;

  const header = (
    <View style={styles.headerBox}>
      <View style={styles.header}>
        <AppText variant="h2" accessibilityRole="header">
          Cupido
        </AppText>
        <View style={styles.headerEnd}>
          {server ? null : <DemoBadge />}
          <SafetyMenu
            targets={
              deck.status === 'ready' && current
                ? [
                    pairMemberTarget(current.id, 'a', current.first.displayName),
                    pairMemberTarget(current.id, 'b', current.second.displayName),
                  ]
                : []
            }
            label="Más opciones de la pareja"
            testID="pair-safety-menu"
            onOpenChange={setSafetyOpen}
            onFinished={() => {
              if (current) deck.exit(current.id);
            }}
          />
        </View>
      </View>
      <View
        style={styles.pill}
        accessible
        accessibilityLabel={`Tu actividad: ${counterText}`}
        testID="session-counter"
      >
        <FlechazoMark size={COUNTER_MARK} sparkle={false} />
        <AppText variant="caption" tone="primary" numberOfLines={1}>
          {counterText}
        </AppText>
      </View>
    </View>
  );

  return (
    <Screen
      scroll={false}
      padded={false}
      header={header}
      footer={showBar ? <ActionBar onDecide={(a) => void commit(a)} /> : undefined}
      contentStyle={styles.screen}
    >
      {toast ? (
        <View style={styles.toast} accessibilityRole="alert" accessibilityLiveRegion="assertive">
          <AppText variant="label" tone="onStrong">
            {toast}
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
  headerBox: { gap: spacing.xs },
  headerEnd: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  pill: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs + spacing.xxs,
    backgroundColor: colors.primarySoft,
    borderRadius: radii.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
  },
  toast: {
    marginHorizontal: spacing.lg,
    marginBottom: spacing.sm,
    padding: spacing.md,
    borderRadius: radii.md,
    backgroundColor: colors.danger,
  },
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
   * El par siguiente, real, justo debajo: al salir la tarjeta se ve sin hueco vacío. Solo se hace
   * visible cuando la actual se mueve (`swipe.underStyle`), para que no asome por detrás.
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
