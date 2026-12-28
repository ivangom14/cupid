import type { ReactNode } from 'react';
import { useState } from 'react';
import { Pressable, StyleSheet, View, type LayoutChangeEvent } from 'react-native';
import Animated from 'react-native-reanimated';

import { AppText, ConnectorMark, FlechazoMark, Icon, mediaCount, ProfilePhoto } from '@/components';
import { colors, radii, shadows, spacing, strokes, typography, verdictColors } from '@/design';
import { VERDICT_LABELS, type CandidatePair, type PublicProfile } from '@/domain';

import type { QuipView } from './hooks';

/** Pie que deja claro que la frase es un juego: ni puntúa ni recomienda; decide quien hace de Cupido. */
export const QUIP_CAPTION = 'Una ocurrencia para animar la cita · decides tú';
const QUIP_MARK = 26;
/** Alto reservado (líneas de texto) para que la frase no mueva las fotos al llegar. */
const QUIP_LINES = 3;
/**
 * Por debajo de este alto disponible (p. ej. 320×568) la tarjeta se compacta: fotos algo más bajas
 * y burbuja sin comillas ni alto reservado de más, para que la frase asome sin desplazar.
 */
const COMPACT_HEIGHT = 360;
const COMPACT_PHOTO_MIN_RATIO = 0.85;
const COMPACT_QUIP_LINES = 2;

const STAMP_MARK = 20;
const CONNECTOR_WIDTH = 30;
const MORE_ICON = 12;
const PHOTO_COUNT_ICON = 12;
/** Las fotos no se estiran más allá de esta proporción alto/ancho (tira vertical, no una rendija). */
const PHOTO_MAX_RATIO = 3;
/** Con muy poco alto disponible, las fotos no bajan de esta proporción alto/ancho (se permite scroll). */
const PHOTO_MIN_RATIO = 1.1;
const GAP = spacing.xs;
const PAD = spacing.sm;
/** Marco de la polaroid: margen blanco y pie con nombre, ciudad y «Ver perfil». */
const FRAME_PAD = spacing.sm;
const CAPTION_H = 64;
/** Hueco superior para la cinta y el giro. */
const TAPE_SPACE = spacing.md;
const FRAME_EXTRA = FRAME_PAD + CAPTION_H + TAPE_SPACE + spacing.md;
const CONNECTOR_BOX = 52;

interface Props {
  pair: CandidatePair;
  /** Ancho de la tarjeta (px): proporciona las fotos y el conector. */
  width: number;
  /**
   * Altura disponible (px) para la tarjeta entera, medida en el contenedor (no en la ventana).
   * Las fotos ocupan lo que sobra tras la frase; con menos espacio del mínimo la tarjeta crece
   * y el contenedor se desplaza.
   */
  availableHeight?: number;
  /** Sin él, la tarjeta es una vista previa inerte (el par siguiente bajo la baraja): sin botones. */
  onOpenProfile?: (profile: PublicProfile) => void;
  /** Estilos animados de los sellos (derecha = ¡Flechazo!, izquierda = No encajan). */
  fitStampStyle?: object;
  noFitStampStyle?: object;
  /** Capa decorativa sobre las dos fotos (animación de ¡Flechazo!). */
  overlay?: ReactNode;
  /** false en cuentas (Fase 5): el gesto aún no valora, así que la ayuda no lo promete. */
  voting?: boolean;
  /**
   * Frase de la pareja (cuentas: la resuelve `useQuip`). Sin ella se usa la incluida en la pareja
   * (demo) y, si no hay ninguna, no se muestra la sección.
   */
  quip?: QuipView;
}

function PersonPhoto({
  profile,
  height,
  onOpen,
  voting,
  side,
}: {
  profile: PublicProfile;
  height: number;
  onOpen?: (profile: PublicProfile) => void;
  voting: boolean;
  side: 'left' | 'right';
}) {
  const count = mediaCount(profile);
  const photo = (
    <View style={[styles.photo, { height }]} testID={`photo-frame-${profile.id}`}>
      <ProfilePhoto profile={profile} index={0} style={StyleSheet.absoluteFill} />
      {count > 1 ? (
        <View
          style={styles.count}
          pointerEvents="none"
          aria-hidden
          testID={`photo-count-${profile.id}`}
        >
          <Icon name="images-outline" size={PHOTO_COUNT_ICON} color={colors.onPhoto} />
          <AppText variant="caption" style={styles.onPhoto}>
            {count}
          </AppText>
        </View>
      ) : null}
    </View>
  );
  // Copia tipo polaroid (Verbena): marco blanco con borde de tinta, cinta y un leve giro.
  const content = (
    <View style={[styles.polaroid, side === 'left' ? styles.tiltLeft : styles.tiltRight]}>
      <View
        style={[styles.tape, side === 'left' ? styles.tapeLeft : styles.tapeRight]}
        pointerEvents="none"
        aria-hidden
      />
      {photo}
      <View style={styles.caption} pointerEvents="none">
        <AppText variant="title" numberOfLines={1} style={styles.name}>
          {`${profile.displayName}, ${profile.age}`}
        </AppText>
        <AppText variant="caption" tone="muted" numberOfLines={1}>
          {profile.city}
        </AppText>
        {onOpen ? (
          <View style={styles.more} aria-hidden>
            <Icon name="eye-outline" size={MORE_ICON} color={colors.onLilac} />
            <AppText variant="caption" tone="onLilac" style={styles.moreText}>
              Ver perfil
            </AppText>
          </View>
        ) : null}
      </View>
    </View>
  );
  return (
    <View style={[styles.flex, side === 'right' ? styles.raised : null]}>
      {onOpen ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Ver perfil de ${profile.displayName}`}
          accessibilityHint={`${count === 1 ? '1 foto' : `${count} fotos`}. ${
            voting
              ? 'Desliza la tarjeta a la derecha para ¡Flechazo! o a la izquierda para No encajan; abrir el perfil no cuenta como voto.'
              : 'Abrir el perfil no cuenta como valoración.'
          }`}
          onPress={() => onOpen(profile)}
          testID={`portrait-${profile.id}`}
        >
          {content}
        </Pressable>
      ) : (
        content
      )}
    </View>
  );
}

/** La frase, en una burbuja propia. Decorativa: sin cifras, iconos de juicio ni botones. */
function QuipBubble({ quip, compact }: { quip: QuipView; compact: boolean }) {
  return (
    <View style={[styles.quip, compact ? styles.quipCompact : null]} testID="pair-quip">
      {compact ? null : (
        <AppText variant="display" tone="primary" style={styles.quipMark} aria-hidden>
          “
        </AppText>
      )}
      <View style={styles.quipBody}>
        <View style={[styles.quipText, compact ? styles.quipTextCompact : null]}>
          {quip.status === 'loading' ? (
            <View
              accessible
              accessibilityLabel="Preparando una ocurrencia"
              aria-busy
              style={styles.skeleton}
              testID="quip-loading"
            >
              <View style={styles.skeletonLine} />
              <View style={[styles.skeletonLine, styles.skeletonShort]} />
            </View>
          ) : (
            <AppText variant="bodyStrong" tone="onLilac" testID="quip-text">
              {quip.text}
            </AppText>
          )}
        </View>
        <AppText variant="caption" tone="onLilac" testID="quip-caption">
          {QUIP_CAPTION}
        </AppText>
      </View>
    </View>
  );
}

/**
 * Tarjeta de pareja: dos fotos grandes lado a lado con nombre y ciudad encima, unidas por el
 * conector; debajo, una frase divertida sobre la pareja. Se decide como una sola unidad. Abrir
 * una foto muestra el perfil; nunca registra voto.
 */
export function PairCard({
  pair,
  width,
  availableHeight,
  onOpenProfile,
  fitStampStyle,
  noFitStampStyle,
  overlay,
  voting = true,
  quip,
}: Props) {
  const [quipH, setQuipH] = useState(0);
  const view: QuipView | undefined =
    quip ?? (pair.quip ? { status: 'ready', text: pair.quip.text } : undefined);
  const { first, second } = pair;
  const colW = Math.max(0, (width - PAD * 2 - GAP) / 2 - FRAME_PAD * 2 - strokes.ink * 2);
  const maxPhoto = colW * PHOTO_MAX_RATIO;
  const compact = availableHeight !== undefined && availableHeight < COMPACT_HEIGHT;
  const minPhoto = colW * (compact ? COMPACT_PHOTO_MIN_RATIO : PHOTO_MIN_RATIO);
  const photoH = Math.round(
    availableHeight === undefined
      ? colW * 1.5
      : Math.min(
          maxPhoto,
          Math.max(minPhoto, availableHeight - quipH - PAD * 2 - GAP - FRAME_EXTRA),
        ),
  );
  const onQuipLayout = (e: LayoutChangeEvent) => {
    const h = Math.round(e.nativeEvent.layout.height);
    if (h !== quipH) setQuipH(h);
  };

  return (
    <View
      style={[styles.card, availableHeight === undefined ? null : { minHeight: availableHeight }]}
      testID={onOpenProfile ? 'pair-card' : undefined}
    >
      <View style={styles.people}>
        <PersonPhoto
          profile={first}
          height={photoH}
          onOpen={onOpenProfile}
          voting={voting}
          side="left"
        />
        <PersonPhoto
          profile={second}
          height={photoH}
          onOpen={onOpenProfile}
          voting={voting}
          side="right"
        />
        <View
          style={[
            styles.connector,
            { top: TAPE_SPACE + FRAME_PAD + photoH / 2 - CONNECTOR_BOX / 2 },
          ]}
          pointerEvents="none"
        >
          <View style={styles.connectorBubble}>
            <ConnectorMark size={CONNECTOR_WIDTH} />
          </View>
        </View>
        <Animated.View
          style={[styles.stamp, styles.stampLeft, fitStampStyle]}
          pointerEvents="none"
          aria-hidden
        >
          <FlechazoMark size={STAMP_MARK} tone="onAccent" sparkle={false} />
          <AppText variant="label" tone="onPrimary">
            {VERDICT_LABELS.fit}
          </AppText>
        </Animated.View>
        <Animated.View
          style={[styles.stamp, styles.stampRight, noFitStampStyle]}
          pointerEvents="none"
          aria-hidden
        >
          <AppText variant="label" tone="onStrong">
            {VERDICT_LABELS.no_fit}
          </AppText>
        </Animated.View>
        {overlay}
      </View>
      <View style={[styles.below, compact ? styles.belowCompact : null]}>
        <View onLayout={onQuipLayout}>
          {view ? <QuipBubble quip={view} compact={compact} /> : null}
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { padding: PAD, gap: GAP },
  flex: { flex: 1, paddingTop: TAPE_SPACE },
  raised: { paddingTop: TAPE_SPACE + spacing.md },
  people: { flexDirection: 'row', gap: GAP },
  polaroid: {
    padding: FRAME_PAD,
    paddingBottom: 0,
    backgroundColor: colors.surface,
    borderRadius: radii.md - 2,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    ...shadows.stickerCorner,
  },
  tiltLeft: { transform: [{ rotate: '-3deg' }] },
  tiltRight: { transform: [{ rotate: '2.6deg' }] },
  tape: {
    position: 'absolute',
    zIndex: 2,
    top: -spacing.md,
    alignSelf: 'center',
    width: 60,
    height: 20,
    borderRadius: 3,
    opacity: 0.92,
  },
  tapeLeft: { backgroundColor: colors.lilac, transform: [{ rotate: '-4deg' }] },
  tapeRight: { backgroundColor: colors.lime, transform: [{ rotate: '5deg' }] },
  photo: { borderRadius: radii.sm - 2, overflow: 'hidden', backgroundColor: colors.backgroundAlt },
  count: {
    position: 'absolute',
    top: spacing.xs + spacing.xxs,
    right: spacing.xs + spacing.xxs,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xxs,
    paddingHorizontal: spacing.xs + spacing.xxs,
    paddingVertical: spacing.xxs,
    borderRadius: radii.pill,
    backgroundColor: colors.photoChip,
  },
  caption: { height: CAPTION_H, justifyContent: 'center', paddingHorizontal: spacing.xxs },
  name: { color: colors.ink },
  more: { flexDirection: 'row', alignItems: 'center', gap: spacing.xxs, marginTop: 2 },
  moreText: { fontSize: 12, lineHeight: 16 },
  onPhoto: { color: colors.onPhoto },
  connector: { position: 'absolute', zIndex: 3, left: 0, right: 0, alignItems: 'center' },
  connectorBubble: {
    width: CONNECTOR_BOX,
    height: CONNECTOR_BOX,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.lime,
    borderRadius: radii.pill,
    borderWidth: strokes.bold,
    borderColor: colors.stroke,
    ...shadows.stickerCorner,
  },
  below: {
    flexGrow: 1,
    justifyContent: 'center',
    paddingHorizontal: spacing.xs,
    paddingTop: spacing.sm,
  },
  quip: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
    padding: spacing.md,
    borderRadius: radii.lg,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    backgroundColor: colors.lilac,
  },
  belowCompact: { paddingTop: 0 },
  quipCompact: { paddingVertical: spacing.xs, paddingHorizontal: spacing.sm },
  quipTextCompact: { minHeight: typography.bodyStrong.lineHeight * COMPACT_QUIP_LINES },
  quipMark: { fontSize: QUIP_MARK, lineHeight: QUIP_MARK },
  quipBody: { flex: 1, gap: spacing.xs },
  quipText: { minHeight: typography.bodyStrong.lineHeight * QUIP_LINES, justifyContent: 'center' },
  skeleton: { gap: spacing.sm },
  skeletonLine: { height: spacing.md, borderRadius: radii.pill, backgroundColor: colors.surface },
  skeletonShort: { width: '60%' },
  stamp: {
    position: 'absolute',
    zIndex: 4,
    top: spacing.xl,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radii.pill,
    borderWidth: strokes.bold,
    borderColor: colors.stroke,
    opacity: 0,
  },
  stampLeft: { left: spacing.sm, backgroundColor: verdictColors.fit.solid },
  stampRight: { right: spacing.sm, backgroundColor: verdictColors.no_fit.solid },
});
