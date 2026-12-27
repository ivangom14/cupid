import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import Animated from 'react-native-reanimated';

import { AppText, Button, FlechazoMark, Icon, PhotoGallery } from '@/components';
import { colors, MIN_TOUCH, PHOTO_ASPECT, radii, shadows, spacing, strokes } from '@/design';
import type { Recommendation } from '@/domain';

export const SUPPORT_EXPLANATION =
  'No es una probabilidad: es cuántos Cupidos de la comunidad han propuesto este perfil.';

export const COMMUNITY_EXPLANATION =
  'Es una sugerencia de la comunidad de Cupidos: no es una probabilidad ni un match. Solo si os interesáis los dos, conectáis.';
export const COMMUNITY_TEXT = 'Los Cupidos creen que podríais encajar';

export function supportText({ supporters }: Recommendation['communitySupport']) {
  return `${supporters} Cupidos creen que encajáis`;
}

export function locationLine(profile: Recommendation['profile']) {
  const km =
    profile.distanceKm != null ? ` · a ${Math.max(1, Math.round(profile.distanceKm))} km` : '';
  return `${profile.city}${km}`;
}

type AnimatedStyle = React.ComponentProps<typeof Animated.View>['style'];

interface Props {
  recommendation: Recommendation;
  onOpenProfile: () => void;
  /** Sellos animados del gesto: «Me interesa» (derecha) y «Descartar» (izquierda). */
  rightStampStyle?: AnimatedStyle;
  leftStampStyle?: AnimatedStyle;
  /**
   * Altura de la foto (px), calculada por la pantalla para que «Nombre, edad» y el primer motivo
   * se vean sin scroll. Sin valor, la foto usa la proporción 4:5.
   */
  photoHeight?: number;
}

/**
 * Propuesta grande: galería con el apoyo de la comunidad arriba y «Nombre, edad» abajo; debajo, los motivos
 * derivados de los datos. Decide el gesto o el pie de la pantalla (esta tarjeta no tiene botones de decisión).
 */
export function RecommendationCard({
  recommendation: r,
  onOpenProfile,
  rightStampStyle,
  leftStampStyle,
  photoHeight,
}: Props) {
  const { profile, communitySupport } = r;
  const [infoOpen, setInfoOpen] = useState(false);
  const reasons = r.affinityReasons.slice(0, 3);
  // Recomendación real: origen comunitario sin cifras. Demo: apoyo simulado con su número.
  const community = r.origin === 'community';

  const overlay = (
    <View style={styles.overlay} pointerEvents="box-none">
      <View style={styles.top} pointerEvents="box-none">
        <View style={styles.support}>
          {community ? (
            <FlechazoMark size={spacing.xl} tone="onLight" />
          ) : (
            <Icon name="people" size={18} color={colors.onLilac} />
          )}
          <AppText variant="label" style={styles.supportText}>
            {community ? COMMUNITY_TEXT : supportText(communitySupport)}
          </AppText>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Qué significa el apoyo de la comunidad"
            aria-expanded={infoOpen}
            onPress={() => setInfoOpen((v) => !v)}
            hitSlop={8}
            style={styles.infoBtn}
          >
            <Icon name="information-circle-outline" size={22} color={colors.onLilac} />
          </Pressable>
        </View>
      </View>
      <View style={styles.bottom} pointerEvents="none">
        <AppText variant="h1" tone="onNight" numberOfLines={1}>
          {profile.displayName}, {profile.age}
        </AppText>
        <AppText variant="bodyStrong" tone="onNight">
          {locationLine(profile)}
        </AppText>
      </View>
      {rightStampStyle ? (
        <Animated.View
          style={[styles.stamp, styles.stampRight, rightStampStyle]}
          pointerEvents="none"
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
        >
          <AppText variant="title">Me interesa</AppText>
        </Animated.View>
      ) : null}
      {leftStampStyle ? (
        <Animated.View
          style={[styles.stamp, styles.stampLeft, leftStampStyle]}
          pointerEvents="none"
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
        >
          <AppText variant="title">Descartar</AppText>
        </Animated.View>
      ) : null}
    </View>
  );

  return (
    <View style={styles.card} testID={`rec-${r.id}`}>
      <PhotoGallery
        profile={profile}
        radius={radii.lg}
        overlay={overlay}
        style={[
          styles.photo,
          photoHeight !== undefined && { height: photoHeight, aspectRatio: undefined },
        ]}
        testID={`rec-gallery-${r.id}`}
      />
      <View style={styles.body}>
        {infoOpen ? (
          <AppText variant="caption" tone="muted" accessibilityLiveRegion="polite">
            {community ? COMMUNITY_EXPLANATION : SUPPORT_EXPLANATION}
          </AppText>
        ) : null}
        {reasons.length > 0 ? (
          <View style={styles.reasons}>
            <AppText variant="overline" tone="onLilac" accessibilityRole="header">
              En común
            </AppText>
            {reasons.map((a) => (
              <View key={a} style={styles.reason}>
                <Icon name="sparkles-outline" size={16} color={colors.onLilac} />
                <AppText variant="bodyStrong" tone="onLilac" style={styles.flex}>
                  {a}
                </AppText>
              </View>
            ))}
          </View>
        ) : null}
        <Button
          label="Ver perfil completo"
          variant="secondary"
          icon="eye-outline"
          onPress={onOpenProfile}
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.lg },
  flex: { flex: 1 },
  // Verbena: foto con borde de tinta; sello de la comunidad y sellos del gesto como pegatinas.
  photo: {
    width: '100%',
    aspectRatio: PHOTO_ASPECT,
    borderWidth: strokes.bold,
    borderColor: colors.stroke,
    borderRadius: radii.lg,
  },
  overlay: {
    flex: 1,
    padding: spacing.lg,
    paddingTop: spacing.xl,
    justifyContent: 'space-between',
  },
  top: { gap: spacing.sm, alignItems: 'flex-start' },
  support: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    backgroundColor: colors.lilac,
    borderRadius: radii.pill,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    paddingVertical: spacing.xs,
    paddingLeft: spacing.md,
    paddingRight: spacing.xs,
    maxWidth: '100%',
    transform: [{ rotate: '-2deg' }],
    ...shadows.stickerCorner,
  },
  supportText: { flexShrink: 1, color: colors.onLilac },
  infoBtn: {
    width: MIN_TOUCH - spacing.sm,
    height: MIN_TOUCH - spacing.sm,
    alignItems: 'center',
    justifyContent: 'center',
  },
  bottom: { gap: spacing.xxs },
  stamp: {
    position: 'absolute',
    top: '40%',
    borderRadius: radii.md,
    borderWidth: strokes.bold,
    borderColor: colors.stroke,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm,
    ...shadows.stickerCorner,
  },
  stampRight: {
    left: spacing.lg,
    backgroundColor: colors.accent,
    transform: [{ rotate: '-10deg' }],
  },
  stampLeft: {
    right: spacing.lg,
    backgroundColor: colors.surface,
    transform: [{ rotate: '10deg' }],
  },
  body: { gap: spacing.lg },
  reasons: {
    gap: spacing.sm,
    padding: spacing.lg,
    borderRadius: radii.xl,
    backgroundColor: colors.lilac,
  },
  reason: { flexDirection: 'row', gap: spacing.sm, alignItems: 'flex-start' },
});
