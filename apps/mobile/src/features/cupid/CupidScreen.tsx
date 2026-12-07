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
  ErrorState,
  Icon,
  LoadingState,
  ProfileDetailSheet,
  Screen,
  ScreenHeader,
} from '@/components';
import { colors, radii, spacing } from '@/design';
import { applicableReasons, VERDICT_LABELS, type PublicProfile } from '@/domain';
import { haptic } from '@/lib/haptics';
import { useSession } from '@/session/SessionProvider';

import { ActionBar } from './ActionBar';
import { DeckSummary } from './DeckSummary';
import { FlechazoMoment } from './FlechazoMoment';
import { PairCard } from './PairCard';
import { ReasonsRow } from './ReasonsRow';
import type { DeckAction } from './swipe';
import { useEvaluationDeck } from './useEvaluationDeck';
import { swipeTouchAction, useSwipeCard } from './useSwipeCard';

const TOAST_MS = 3500;
const KEY_ACTIONS: Record<string, DeckAction | 'undo'> = {
  ArrowRight: 'fit',
  ArrowLeft: 'no_fit',
  ArrowUp: 'unsure',
  '?': 'unsure',
  s: 'skip',
  S: 'skip',
  Backspace: 'undo',
  z: 'undo',
  Z: 'undo',
};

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

export function CupidScreen({ active = true }: Props) {
  const deck = useEvaluationDeck();
  const { activity } = useSession();
  const { width: windowWidth } = useWindowDimensions();
  const [cardW, setCardW] = useState(() => Math.min(windowWidth - spacing.lg * 2, 448));
  const [sheetProfile, setSheetProfile] = useState<PublicProfile | null>(null);
  const [flechazo, setFlechazo] = useState(0);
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

  const commitRef = useRef<(action: DeckAction) => Promise<void>>(async () => undefined);
  const swipe = useSwipeCard({ width: cardW, onSwipe: (a) => void commitRef.current(a) });
  const { animateOut, enter, hide } = swipe;
  const { decide, undo, status } = deck;

  /** Punto único de entrada: gesto, botones y teclado terminan aquí y luego en `decide`. */
  const commit = useCallback(
    async (action: DeckAction) => {
      if (busy.current || status !== 'ready' || sheetProfile) return;
      busy.current = true;
      let advanced = false;
      try {
        await new Promise<void>((resolve) => animateOut(action, resolve));
        const result = await decide(action);
        if (result === 'done') {
          advanced = true;
          haptic(action === 'fit' ? 'success' : 'light');
          announce(action === 'skip' ? 'Pareja saltada' : `${VERDICT_LABELS[action]}: registrado`);
          if (action === 'fit') setFlechazo((n) => n + 1);
        } else if (result === 'failed') {
          showToast('No se pudo guardar tu evaluación. Inténtalo de nuevo.');
        }
      } finally {
        if (advanced) revealNext.current = true;
        else enter();
        busy.current = false;
      }
    },
    [animateOut, decide, enter, showToast, sheetProfile, status],
  );
  useEffect(() => {
    commitRef.current = commit;
  }, [commit]);

  const handleUndo = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    try {
      hide();
      const result = await undo();
      if (result === 'done') announce('Última decisión deshecha');
      else if (result === 'failed') showToast('No se pudo deshacer. Inténtalo de nuevo.');
    } finally {
      enter();
      busy.current = false;
    }
  }, [enter, hide, showToast, undo]);
  const undoRef = useRef(handleUndo);
  useEffect(() => {
    undoRef.current = handleUndo;
  }, [handleUndo]);

  const sheetOpen = sheetProfile !== null;
  useEffect(() => {
    if (Platform.OS !== 'web' || !active || sheetOpen || typeof document === 'undefined') return;
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
      const t = e.target as HTMLElement | null;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      const mapped = KEY_ACTIONS[e.key];
      if (!mapped) return;
      e.preventDefault();
      if (mapped === 'undo') void undoRef.current();
      else void commitRef.current(mapped);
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

  const { current } = deck;
  const currentId = current?.id;
  useLayoutEffect(() => {
    if (!revealNext.current) return;
    revealNext.current = false;
    enter(true);
  }, [currentId, enter]);
  const progress = deck.hasMore
    ? `Pareja ${deck.index + 1}`
    : `${deck.index + 1} de ${deck.loaded}`;

  let body;
  if (deck.status === 'loading') {
    body = <LoadingState label="Buscando parejas para evaluar…" />;
  } else if (deck.status === 'error') {
    body = <ErrorState onRetry={deck.refetch} />;
  } else if (deck.status === 'done' || !current) {
    body = (
      <DeckSummary
        activity={activity}
        onRestart={deck.restart}
        onUndo={deck.canUndo ? () => void handleUndo() : undefined}
      />
    );
  } else {
    body = (
      <>
        <View style={styles.stack} onLayout={onLayout}>
          {deck.next ? <View style={[styles.layer, styles.layerBack]} /> : null}
          {deck.next ? (
            <View
              style={styles.nextCard}
              pointerEvents="none"
              aria-hidden
              accessibilityElementsHidden
              importantForAccessibility="no-hide-descendants"
              testID="next-pair-preview"
            >
              <PairCard pair={deck.next} width={cardW} />
            </View>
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
                onOpenProfile={openProfile}
                fitStampStyle={swipe.fitStamp}
                noFitStampStyle={swipe.noFitStamp}
              />
            </Animated.View>
          </GestureDetector>
        </View>
        <ReasonsRow
          key={current.id}
          reasons={applicableReasons(current)}
          selected={deck.reasons}
          onToggle={deck.toggleReason}
        />
      </>
    );
  }

  const showBar = deck.status === 'ready';

  return (
    <Screen
      scroll={false}
      padded={false}
      header={<ScreenHeader title="Cupido" />}
      contentStyle={styles.screen}
    >
      <View style={styles.statusRow}>
        <View
          style={styles.pill}
          accessible
          accessibilityLabel={`Tu actividad: ${plural(activity.evaluated, 'evaluada', 'evaluadas')}, ${plural(activity.fit, 'flechazo', 'flechazos')}`}
          testID="session-counter"
        >
          <Icon name="flash" size={14} color={colors.primary} />
          <AppText variant="caption" tone="primary">
            {`${plural(activity.evaluated, 'evaluada', 'evaluadas')} · ${plural(activity.fit, 'flechazo', 'flechazos')}`}
          </AppText>
        </View>
        {deck.status === 'ready' ? (
          <AppText variant="caption" tone="muted" testID="deck-progress">
            {progress}
          </AppText>
        ) : null}
      </View>
      {toast ? (
        <View style={styles.toast} accessibilityRole="alert" accessibilityLiveRegion="assertive">
          <AppText variant="label" tone="onPrimary">
            {toast}
          </AppText>
        </View>
      ) : null}
      <ScrollView
        style={styles.flex}
        contentContainerStyle={styles.deckContent}
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
      >
        {body}
      </ScrollView>
      {showBar ? (
        <ActionBar
          canUndo={deck.canUndo}
          onDecide={(a) => void commit(a)}
          onUndo={() => void handleUndo()}
        />
      ) : null}
      <FlechazoMoment trigger={flechazo} />
      <ProfileDetailSheet
        profile={sheetProfile}
        visible={sheetOpen}
        onClose={() => setSheetProfile(null)}
        context="Parte de la pareja que estás valorando"
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  screen: { paddingBottom: spacing.xs },
  statusRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.sm,
  },
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs + 2,
    backgroundColor: colors.primarySoft,
    borderRadius: radii.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 1,
  },
  toast: {
    marginHorizontal: spacing.lg,
    marginBottom: spacing.sm,
    padding: spacing.md,
    borderRadius: radii.md,
    backgroundColor: colors.danger,
  },
  deckContent: { paddingHorizontal: spacing.lg, paddingBottom: spacing.sm, gap: spacing.xs },
  stack: { marginBottom: spacing.md },
  layer: {
    position: 'absolute',
    top: spacing.md,
    left: spacing.md,
    right: spacing.md,
    bottom: -spacing.sm,
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.border,
  },
  /** El par siguiente, real, justo debajo: al salir la tarjeta se ve sin hueco vacío. */
  nextCard: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    overflow: 'hidden',
    borderRadius: radii.lg,
  },
  layerBack: { left: spacing.xxl, right: spacing.xxl, bottom: -spacing.md - 2, opacity: 0.7 },
});
