import { LinearGradient } from 'expo-linear-gradient';
import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Button, Card, Chip, Icon, Portrait, SimulatedTag } from '@/components';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import type { Recommendation } from '@/domain';

export const SUPPORT_EXPLANATION =
  'Es la opinión de personas de la comunidad que han visto vuestros perfiles. No es una predicción ni una probabilidad de compatibilidad.';

export function supportText({ supporters }: Recommendation['communitySupport']) {
  return `${supporters} Cupidos creen que encajáis`;
}

export function locationLine(profile: Recommendation['profile']) {
  const km =
    profile.distanceKm != null ? ` · a ${Math.max(1, Math.round(profile.distanceKm))} km` : '';
  return `${profile.city}${km}`;
}

interface Props {
  recommendation: Recommendation;
  onOpenProfile: () => void;
}

/**
 * Tarjeta grande de una propuesta pendiente. Las acciones (Me interesa / Descartar) viven en la barra fija
 * de la pantalla para estar siempre visibles; nunca se decide con un gesto.
 */
export function RecommendationCard({ recommendation: r, onOpenProfile }: Props) {
  const { profile, communitySupport } = r;
  const [infoOpen, setInfoOpen] = useState(false);
  return (
    <Card padded={false} style={styles.card} testID={`rec-${r.id}`}>
      <View style={styles.photo}>
        <Portrait
          spec={profile.portraits[0]!}
          name={profile.displayName}
          style={StyleSheet.absoluteFill}
        />
        <LinearGradient
          colors={[colors.scrimTop, colors.scrimBottom]}
          style={styles.scrim}
          pointerEvents="none"
        />
        <View style={styles.overlay} pointerEvents="none">
          <AppText variant="h1" tone="onNight" numberOfLines={1}>
            {profile.displayName}, {profile.age}
          </AppText>
          <AppText variant="bodyStrong" tone="onNight">
            {locationLine(profile)}
          </AppText>
          <AppText variant="body" tone="onNight" numberOfLines={2}>
            {profile.tagline}
          </AppText>
        </View>
      </View>

      <View style={styles.body}>
        {r.sharedInterests.length > 0 ? (
          <View style={styles.chips}>
            {r.sharedInterests.map((i) => (
              <Chip key={i} label={i} tone="lime" size="sm" />
            ))}
          </View>
        ) : null}

        <View style={styles.reasons}>
          <AppText variant="overline" tone="subtle" accessibilityRole="header">
            Por qué os proponen
          </AppText>
          {r.affinityReasons.slice(0, 3).map((a) => (
            <View key={a} style={styles.reason}>
              <Icon name="sparkles-outline" size={16} color={colors.primary} />
              <AppText variant="body" style={styles.flex}>
                {a}
              </AppText>
            </View>
          ))}
        </View>

        <View style={styles.support}>
          <View style={styles.supportRow}>
            <Icon name="people" size={18} color={colors.primary} />
            <AppText variant="label" tone="primary" style={styles.flex}>
              {supportText(communitySupport)}
            </AppText>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Qué significa el apoyo de la comunidad"
              accessibilityState={{ expanded: infoOpen }}
              onPress={() => setInfoOpen((v) => !v)}
              hitSlop={4}
              style={styles.infoBtn}
            >
              <Icon name="information-circle-outline" size={24} color={colors.primary} />
            </Pressable>
          </View>
          {communitySupport.isSimulated ? <SimulatedTag label="Simulado" /> : null}
          {infoOpen ? (
            <AppText variant="caption" tone="muted" accessibilityLiveRegion="polite">
              {SUPPORT_EXPLANATION}
            </AppText>
          ) : null}
        </View>

        <Button label="Ver perfil" variant="secondary" icon="eye-outline" onPress={onOpenProfile} />
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { overflow: 'hidden', borderRadius: radii.lg },
  flex: { flex: 1 },
  photo: { width: '100%', aspectRatio: 1.15, backgroundColor: colors.primarySoft },
  scrim: { position: 'absolute', left: 0, right: 0, bottom: 0, height: '60%' },
  overlay: {
    position: 'absolute',
    left: spacing.lg,
    right: spacing.lg,
    bottom: spacing.lg,
    gap: 2,
  },
  body: { padding: spacing.lg, gap: spacing.lg },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  reasons: { gap: spacing.sm },
  reason: { flexDirection: 'row', gap: spacing.sm, alignItems: 'flex-start' },
  support: {
    backgroundColor: colors.primarySoft,
    borderRadius: radii.md,
    paddingVertical: spacing.xs,
    paddingLeft: spacing.md,
    paddingRight: spacing.xs,
    gap: spacing.xs,
    paddingBottom: spacing.md,
  },
  supportRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  infoBtn: { width: MIN_TOUCH, height: MIN_TOUCH, alignItems: 'center', justifyContent: 'center' },
});
