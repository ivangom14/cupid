import { Pressable, StyleSheet, View } from 'react-native';
import Animated from 'react-native-reanimated';

import { AppText, Card, Chip, ConnectorMark, Icon, Portrait, type IconName } from '@/components';
import { colors, radii, shadows, spacing, verdictColors } from '@/design';
import {
  intentLabel,
  sparksForPair,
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

interface Props {
  pair: CandidatePair;
  /** Ancho de la tarjeta (px), para proporcionar el conector. */
  width: number;
  /** Sin él, la tarjeta es una vista previa inerte (el par siguiente bajo la baraja): sin botones. */
  onOpenProfile?: (profile: PublicProfile) => void;
  /** Estilos animados de los sellos (derecha = ¡Flechazo!, izquierda = No encajan). */
  fitStampStyle?: object;
  noFitStampStyle?: object;
}

function Person({
  profile,
  onOpen,
}: {
  profile: PublicProfile;
  onOpen?: (profile: PublicProfile) => void;
}) {
  const [main] = profile.portraits;
  const portrait = main ? (
    <Portrait spec={main} name={profile.displayName} radius={radii.md} style={styles.portrait} />
  ) : null;
  return (
    <View style={styles.person}>
      {onOpen ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Ver perfil de ${profile.displayName}`}
          accessibilityHint="Desliza la tarjeta a la derecha para ¡Flechazo!, a la izquierda para No encajan, o usa los botones de abajo."
          onPress={() => onOpen(profile)}
          testID={`portrait-${profile.id}`}
        >
          {portrait}
        </Pressable>
      ) : (
        portrait
      )}
      <AppText variant="bodyStrong" numberOfLines={2}>
        {`${profile.displayName}, ${profile.age}`}
      </AppText>
      <View style={styles.cityRow}>
        <Icon name="location-outline" size={14} color={colors.inkMuted} />
        <AppText variant="caption" tone="muted" numberOfLines={1} style={styles.flex}>
          {profile.city}
        </AppText>
      </View>
      <AppText variant="caption" tone="muted" numberOfLines={2}>
        {profile.tagline}
      </AppText>
      <View style={styles.interests}>
        {profile.interests.slice(0, 2).map((i) => (
          <Chip key={i} label={i} size="sm" tone="outline" />
        ))}
      </View>
    </View>
  );
}

/** Tarjeta de pareja: dos retratos unidos por el conector, que se decide como una sola unidad. */
export function PairCard({ pair, width, onOpenProfile, fitStampStyle, noFitStampStyle }: Props) {
  const sparks = sparksForPair(pair);
  const colW = Math.max(0, (width - spacing.md * 2 - spacing.sm) / 2);
  const connectorTop = spacing.md + (colW * 4) / 3 / 2 - 18;
  const { first, second } = pair;
  const intents =
    first.relationshipIntent && first.relationshipIntent === second.relationshipIntent
      ? null
      : [first, second].filter((p) => p.relationshipIntent);

  return (
    <Card padded={false} style={styles.card} testID={onOpenProfile ? 'pair-card' : undefined}>
      <View style={styles.people}>
        <Person profile={first} onOpen={onOpenProfile} />
        <Person profile={second} onOpen={onOpenProfile} />
        <View style={[styles.connector, { top: connectorTop }]} pointerEvents="none">
          <View style={styles.connectorBubble}>
            <ConnectorMark size={52} />
          </View>
        </View>
      </View>
      <View style={styles.sparksBox}>
        <AppText variant="overline" tone="subtle">
          Chispas en común
        </AppText>
        <View style={styles.sparks}>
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
        {intents && intents.length > 0 ? (
          <AppText variant="caption" tone="muted">
            {intents
              .map((p) =>
                p.relationshipIntent
                  ? `${p.displayName.split(' ')[0]}: ${intentLabel(p.relationshipIntent)}`
                  : '',
              )
              .join(' · ')}
          </AppText>
        ) : null}
      </View>
      <Animated.View style={[styles.stamp, styles.stampLeft, fitStampStyle]} pointerEvents="none">
        <AppText variant="label" tone="onPrimary">
          ¡Flechazo!
        </AppText>
      </Animated.View>
      <Animated.View
        style={[styles.stamp, styles.stampRight, noFitStampStyle]}
        pointerEvents="none"
      >
        <AppText variant="label" tone="onPrimary">
          No encajan
        </AppText>
      </Animated.View>
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { padding: spacing.md, gap: spacing.sm, ...shadows.card },
  people: { flexDirection: 'row', gap: spacing.sm },
  person: { flex: 1, gap: spacing.xs },
  portrait: { width: '100%', aspectRatio: 3 / 4 },
  cityRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  flex: { flex: 1 },
  interests: { gap: spacing.xs, alignItems: 'flex-start' },
  connector: { position: 'absolute', left: 0, right: 0, alignItems: 'center' },
  connectorBubble: {
    backgroundColor: colors.surface,
    borderRadius: radii.pill,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
    ...shadows.soft,
  },
  sparksBox: { gap: spacing.xs },
  sparks: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  stamp: {
    position: 'absolute',
    top: spacing.lg,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radii.pill,
    opacity: 0,
  },
  stampLeft: { left: spacing.lg, backgroundColor: verdictColors.fit.solid },
  stampRight: { right: spacing.lg, backgroundColor: verdictColors.no_fit.solid },
});
