import type { ReactNode } from 'react';
import { useState } from 'react';
import { Pressable, StyleSheet, View, type LayoutChangeEvent } from 'react-native';
import Animated from 'react-native-reanimated';

import {
  AppText,
  ConnectorMark,
  FlechazoMark,
  Icon,
  mediaCount,
  ProfilePhoto,
  type IconName,
} from '@/components';
import { colors, radii, shadows, spacing, strokes, verdictColors } from '@/design';
import {
  sparksForPair,
  VERDICT_LABELS,
  type AffinitySpark,
  type CandidatePair,
  type PublicProfile,
  type SparkKind,
} from '@/domain';

/** Cada tipo de chispa: icono + color (nunca solo color) y nombre para lectores de pantalla. */
const SPARK_STYLES: Record<SparkKind, { icon: IconName; bg: string; fg: string; kind: string }> = {
  interest: { icon: 'sparkles-outline', bg: colors.lilac, fg: colors.onLilac, kind: 'Afición' },
  trait: { icon: 'person-outline', bg: colors.surface, fg: colors.onLilac, kind: 'Rasgo' },
  lifestyle: { icon: 'leaf-outline', bg: colors.surface, fg: colors.onLilac, kind: 'Hábito' },
  goal: { icon: 'flag-outline', bg: colors.surface, fg: colors.onLilac, kind: 'Objetivo' },
  plan: { icon: 'arrow-forward', bg: colors.surface, fg: colors.onLilac, kind: 'Plan' },
  nearby: {
    icon: 'location-outline',
    bg: colors.backgroundAlt,
    fg: colors.inkMuted,
    kind: 'Cercanía',
  },
};

const STAMP_MARK = 20;
const CONNECTOR_WIDTH = 30;
const SPARK_ICON = 12;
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
   * Las fotos ocupan lo que sobra tras las chispas; con menos espacio del mínimo la tarjeta crece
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
            <Icon name="eye-outline" size={SPARK_ICON} color={colors.onLilac} />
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

function SparkChip({ spark }: { spark: AffinitySpark }) {
  const s = SPARK_STYLES[spark.kind];
  return (
    <View
      style={[styles.spark, { backgroundColor: s.bg }]}
      accessible
      accessibilityLabel={`${s.kind}: ${spark.label}`}
      testID={`spark-${spark.kind}`}
    >
      <Icon name={s.icon} size={SPARK_ICON} color={s.fg} />
      <AppText variant="caption" numberOfLines={1} style={{ color: s.fg }}>
        {spark.label}
      </AppText>
    </View>
  );
}

/**
 * Tarjeta de pareja: dos fotos grandes lado a lado con nombre y ciudad encima, unidas por el
 * conector; debajo, las «Chispas en común» (intención, aficiones, hábitos, cercanía).
 * Se decide como una sola unidad. Abrir una foto muestra el perfil; nunca registra voto.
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
}: Props) {
  const [sparksH, setSparksH] = useState(0);
  const sparks = sparksForPair(pair);
  const { first, second } = pair;
  const colW = Math.max(0, (width - PAD * 2 - GAP) / 2 - FRAME_PAD * 2 - strokes.ink * 2);
  const maxPhoto = colW * PHOTO_MAX_RATIO;
  const minPhoto = colW * PHOTO_MIN_RATIO;
  const photoH = Math.round(
    availableHeight === undefined
      ? colW * 1.5
      : Math.min(
          maxPhoto,
          Math.max(minPhoto, availableHeight - sparksH - PAD * 2 - GAP - FRAME_EXTRA),
        ),
  );
  const onSparksLayout = (e: LayoutChangeEvent) => {
    const h = Math.round(e.nativeEvent.layout.height);
    if (h !== sparksH) setSparksH(h);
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
      <View style={styles.below}>
        <View style={styles.sparksBox} onLayout={onSparksLayout}>
          <AppText variant="overline" tone="subtle">
            Chispas en común
          </AppText>
          <View style={styles.chips}>
            {sparks.length === 0 ? (
              <AppText variant="caption" tone="muted">
                {pair.assignmentId
                  ? 'Dos formas diferentes de ver la vida. ¿Crees que podrían encajar?'
                  : 'Sin puntos en común evidentes: decide con tu intuición.'}
              </AppText>
            ) : (
              sparks.map((s) => <SparkChip key={`${s.kind}-${s.label}`} spark={s} />)
            )}
          </View>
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
  sparksBox: { gap: spacing.xs, paddingVertical: spacing.xs },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  spark: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    alignSelf: 'flex-start',
    maxWidth: '100%',
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xxs,
    borderRadius: radii.pill,
  },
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
