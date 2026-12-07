import { LinearGradient } from 'expo-linear-gradient';
import { useState } from 'react';
import { Pressable, StyleSheet, View, type LayoutChangeEvent } from 'react-native';
import Animated from 'react-native-reanimated';

import {
  AppText,
  Card,
  Chip,
  ConnectorMark,
  FlechazoMark,
  Icon,
  ProfilePhoto,
  type IconName,
} from '@/components';
import { colors, PHOTO_ASPECT, radii, shadows, spacing, verdictColors } from '@/design';
import {
  highlightsFor,
  intentLabel,
  sparksForPair,
  VERDICT_LABELS,
  type CandidatePair,
  type PublicProfile,
  type SparkKind,
} from '@/domain';

const SPARK_ICONS: Record<SparkKind, IconName> = {
  interest: 'sparkles-outline',
  lifestyle: 'leaf-outline',
  goal: 'flash',
  intent: 'checkmark-circle',
  plan: 'arrow-forward',
  nearby: 'location-outline',
};

const STAMP_MARK = 20;
const CONNECTOR_WIDTH = 44;

interface Props {
  pair: CandidatePair;
  /** Ancho de la tarjeta (px): proporciona las fotos y el conector. */
  width: number;
  /**
   * Altura disponible (px) para la tarjeta entera. Las fotos ocupan lo que sobra tras el texto:
   * entre un cuadrado y la proporción 4:5. Con menos espacio la tarjeta desborda y se desplaza.
   */
  availableHeight?: number;
  /** Sin él, la tarjeta es una vista previa inerte (el par siguiente bajo la baraja): sin botones. */
  onOpenProfile?: (profile: PublicProfile) => void;
  /** Estilos animados de los sellos (derecha = ¡Flechazo!, izquierda = No encajan). */
  fitStampStyle?: object;
  noFitStampStyle?: object;
}

function PersonPhoto({
  profile,
  height,
  onOpen,
}: {
  profile: PublicProfile;
  height: number;
  onOpen?: (profile: PublicProfile) => void;
}) {
  const content = (
    <View style={[styles.photo, { height }]}>
      <ProfilePhoto profile={profile} index={0} style={StyleSheet.absoluteFill} />
      <LinearGradient
        colors={[colors.scrimTop, colors.scrimBottom]}
        style={styles.scrim}
        pointerEvents="none"
      />
      <View style={styles.caption} pointerEvents="none">
        <AppText variant="bodyStrong" numberOfLines={1} style={styles.onPhoto}>
          {`${profile.displayName}, ${profile.age}`}
        </AppText>
        <View style={styles.cityRow}>
          <Icon name="location-outline" size={13} color={colors.onPhotoMuted} />
          <AppText variant="caption" numberOfLines={1} style={[styles.flex, styles.onPhotoMuted]}>
            {profile.city}
          </AppText>
        </View>
      </View>
    </View>
  );
  return (
    <View style={styles.flex}>
      {onOpen ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Ver perfil de ${profile.displayName}`}
          accessibilityHint="Desliza la tarjeta a la derecha para ¡Flechazo!, a la izquierda para No encajan, o usa los botones de abajo."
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

/** Intereses propios que no comparte con la otra persona, más su intención si difiere. */
function PersonChips({
  profile,
  other,
  showIntent,
}: {
  profile: PublicProfile;
  other: PublicProfile;
  showIntent: boolean;
}) {
  const highlights = highlightsFor(profile, other);
  return (
    <View style={[styles.flex, styles.chips]}>
      {highlights.map((i) => (
        <Chip key={i} label={i} size="sm" tone="outline" />
      ))}
      {showIntent && profile.relationshipIntent ? (
        <Chip label={intentLabel(profile.relationshipIntent)} size="sm" tone="neutral" />
      ) : null}
    </View>
  );
}

/**
 * Tarjeta de pareja: dos fotos grandes lado a lado con nombre y ciudad encima, unidas por el
 * conector; debajo, lo propio de cada persona y las «Chispas en común» (sin repetir nada).
 * Se decide como una sola unidad.
 */
export function PairCard({
  pair,
  width,
  availableHeight,
  onOpenProfile,
  fitStampStyle,
  noFitStampStyle,
}: Props) {
  const [belowH, setBelowH] = useState(0);
  const sparks = sparksForPair(pair);
  const { first, second } = pair;
  const sameIntent = Boolean(
    first.relationshipIntent && first.relationshipIntent === second.relationshipIntent,
  );
  const colW = Math.max(0, (width - spacing.md * 2 - spacing.sm) / 2);
  const maxPhoto = colW / PHOTO_ASPECT;
  const photoH = Math.round(
    availableHeight === undefined
      ? maxPhoto
      : Math.min(maxPhoto, Math.max(colW, availableHeight - belowH - spacing.md * 2 - spacing.sm)),
  );
  const onBelowLayout = (e: LayoutChangeEvent) => {
    const h = Math.round(e.nativeEvent.layout.height);
    if (h !== belowH) setBelowH(h);
  };
  const showChips = (p: PublicProfile, o: PublicProfile) =>
    highlightsFor(p, o).length > 0 || (!sameIntent && Boolean(p.relationshipIntent));

  return (
    <Card padded={false} style={styles.card} testID={onOpenProfile ? 'pair-card' : undefined}>
      <View style={styles.people}>
        <PersonPhoto profile={first} height={photoH} onOpen={onOpenProfile} />
        <PersonPhoto profile={second} height={photoH} onOpen={onOpenProfile} />
        <View
          style={[styles.connector, { top: photoH / 2 - CONNECTOR_WIDTH / 3 }]}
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
          <FlechazoMark size={STAMP_MARK} color={colors.onPrimary} accentColor={colors.onPrimary} />
          <AppText variant="label" tone="onPrimary">
            {VERDICT_LABELS.fit}
          </AppText>
        </Animated.View>
        <Animated.View
          style={[styles.stamp, styles.stampRight, noFitStampStyle]}
          pointerEvents="none"
          aria-hidden
        >
          <AppText variant="label" tone="onPrimary">
            {VERDICT_LABELS.no_fit}
          </AppText>
        </Animated.View>
      </View>
      <View style={styles.below} onLayout={onBelowLayout}>
        {showChips(first, second) || showChips(second, first) ? (
          <View style={styles.columns}>
            <PersonChips profile={first} other={second} showIntent={!sameIntent} />
            <PersonChips profile={second} other={first} showIntent={!sameIntent} />
          </View>
        ) : null}
        <View style={styles.sparksBox}>
          <AppText variant="overline" tone="subtle">
            Chispas en común
          </AppText>
          <View style={styles.chips}>
            {sparks.length === 0 ? (
              <AppText variant="caption" tone="muted">
                Sin puntos en común evidentes: decide con tu intuición.
              </AppText>
            ) : (
              sparks.map((s) => (
                <Chip
                  key={`${s.kind}-${s.label}`}
                  label={s.label}
                  icon={SPARK_ICONS[s.kind]}
                  tone="lime"
                  size="sm"
                />
              ))
            )}
          </View>
        </View>
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { padding: spacing.md, gap: spacing.sm, ...shadows.card },
  flex: { flex: 1 },
  people: { flexDirection: 'row', gap: spacing.sm },
  photo: { borderRadius: radii.md, overflow: 'hidden', backgroundColor: colors.backgroundAlt },
  scrim: { position: 'absolute', left: 0, right: 0, bottom: 0, top: '45%' },
  caption: { position: 'absolute', left: spacing.sm, right: spacing.sm, bottom: spacing.sm },
  onPhoto: { color: colors.onPhoto },
  onPhotoMuted: { color: colors.onPhotoMuted },
  cityRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  connector: { position: 'absolute', left: 0, right: 0, alignItems: 'center' },
  connectorBubble: {
    backgroundColor: colors.surface,
    borderRadius: radii.pill,
    paddingHorizontal: spacing.xs + 2,
    paddingVertical: spacing.xs,
    ...shadows.soft,
  },
  below: { gap: spacing.sm },
  columns: { flexDirection: 'row', gap: spacing.sm },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  sparksBox: { gap: spacing.xs },
  stamp: {
    position: 'absolute',
    top: spacing.sm,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radii.pill,
    opacity: 0,
  },
  stampLeft: { left: spacing.sm, backgroundColor: verdictColors.fit.solid },
  stampRight: { right: spacing.sm, backgroundColor: verdictColors.no_fit.solid },
});
