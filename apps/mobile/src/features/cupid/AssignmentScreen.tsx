import { useState } from 'react';
import {
  ScrollView,
  StyleSheet,
  useWindowDimensions,
  View,
  type LayoutChangeEvent,
} from 'react-native';

import {
  AppText,
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  ProfileDetailSheet,
  Screen,
} from '@/components';
import { colors, radii, spacing } from '@/design';
import type { PublicProfile } from '@/domain';

import { PairCard } from './PairCard';
import { useAssignmentDeck } from './useAssignmentDeck';

const DECK_PAD_TOP = spacing.xs;
const DECK_PAD_BOTTOM = spacing.sm;
const DECK_PAD_X = spacing.md;

export const NO_VOTES_NOTICE = 'Las valoraciones llegarán pronto: todavía no cuentan.';
export const PREVIEW_LABEL = 'Ver otra pareja · prueba, no cuenta';

/**
 * Cupido en cuentas (Fase 5): muestra las parejas que el servidor asigna a esta persona. Todavía NO
 * hay valoraciones: ni gesto ni botones registran nada. Con `previewNavigation` hay un único control,
 * etiquetado como prueba, para ver otra pareja. Nunca usa datos de la demo.
 */
export function AssignmentScreen({ active = true }: { active?: boolean }) {
  const deck = useAssignmentDeck(active);
  const { width: windowWidth } = useWindowDimensions();
  const [cardW, setCardW] = useState(() => Math.min(windowWidth - DECK_PAD_X * 2, 448));
  const [areaH, setAreaH] = useState(0);
  const [sheetProfile, setSheetProfile] = useState<PublicProfile | null>(null);

  const onLayout = (e: LayoutChangeEvent) => {
    const w = Math.round(e.nativeEvent.layout.width);
    if (w > 0 && w !== cardW) setCardW(w);
  };
  const onAreaLayout = (e: LayoutChangeEvent) => {
    const h = Math.round(e.nativeEvent.layout.height);
    if (h > 0 && h !== areaH) setAreaH(h);
  };
  const cardH = areaH > 0 ? areaH - (DECK_PAD_TOP + DECK_PAD_BOTTOM) : undefined;
  const { current } = deck;

  let body;
  if (deck.status === 'loading') {
    body = <LoadingState label="Buscando parejas para ti…" />;
  } else if (deck.status === 'error') {
    body = <ErrorState onRetry={deck.retry} message={deck.errorMessage} />;
  } else if (deck.status === 'no_role') {
    body = (
      <EmptyState
        title="Cupido no está activado en tu cuenta"
        message="Activa el rol de Cupido en tu perfil y completa tus datos para recibir parejas que valorar."
      />
    );
  } else if (deck.status === 'empty' || !current) {
    body = (
      <EmptyState
        title="Todavía no hay parejas disponibles para evaluar"
        message="Cuando haya personas que conocer, aparecerán aquí para que les eches una mano."
      />
    );
  } else {
    body = (
      <View onLayout={onLayout}>
        <PairCard
          key={current.assignmentId}
          pair={current}
          width={cardW}
          availableHeight={cardH}
          onOpenProfile={setSheetProfile}
          voting={false}
        />
      </View>
    );
  }

  const footer =
    deck.status === 'ready' ? (
      <View style={styles.footer} testID="assignment-footer">
        <AppText variant="caption" tone="muted" style={styles.center}>
          {NO_VOTES_NOTICE}
        </AppText>
        {deck.previewNavigation ? (
          <Button
            label={PREVIEW_LABEL}
            variant="secondary"
            icon="refresh"
            onPress={() => void deck.previewSkip()}
            disabled={deck.skipping}
            testID="preview-skip"
          />
        ) : null}
      </View>
    ) : undefined;

  const header = (
    <AppText variant="h2" accessibilityRole="header">
      Cupido
    </AppText>
  );

  return (
    <Screen
      scroll={false}
      padded={false}
      header={header}
      footer={footer}
      contentStyle={styles.screen}
    >
      {deck.notice ? (
        <View style={styles.notice} accessibilityRole="alert" accessibilityLiveRegion="assertive">
          <AppText variant="label" tone="onPrimary">
            {deck.notice}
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
        </ScrollView>
      </View>
      <ProfileDetailSheet
        profile={sheetProfile}
        visible={sheetProfile !== null}
        onClose={() => setSheetProfile(null)}
        context="Parte de la pareja que te han asignado"
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  screen: { paddingBottom: 0 },
  center: { textAlign: 'center' },
  footer: { gap: spacing.sm },
  notice: {
    marginHorizontal: spacing.lg,
    marginBottom: spacing.sm,
    padding: spacing.md,
    borderRadius: radii.md,
    backgroundColor: colors.primary,
  },
  deckContent: {
    flexGrow: 1,
    paddingHorizontal: DECK_PAD_X,
    paddingTop: DECK_PAD_TOP,
    paddingBottom: DECK_PAD_BOTTOM,
  },
});
