import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Button, ProfilePhoto } from '@/components';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import type { Recommendation } from '@/domain';

import { locationLine } from './RecommendationCard';

interface Props {
  recommendation: Recommendation;
  busy?: boolean;
  onOpenProfile: () => void;
  /** Cambia una descartada a «Me interesa». */
  onAccept: () => void;
  /** Devuelve una descartada a «Nuevas». */
  onRecover: () => void;
}

/** Propuesta ya revisada. Todo es local: en la demo la otra persona nunca responde. */
export function ReviewedRow({
  recommendation: r,
  busy,
  onOpenProfile,
  onAccept,
  onRecover,
}: Props) {
  const { profile } = r;
  const accepted = r.status === 'accepted';
  return (
    <View style={styles.row} testID={`reviewed-${r.id}`}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Ver perfil de ${profile.displayName}`}
        onPress={onOpenProfile}
        style={styles.top}
      >
        <ProfilePhoto profile={profile} crop="head" radius={radii.pill} style={styles.avatar} />
        <View style={styles.flex}>
          <AppText variant="title" numberOfLines={1}>
            {profile.displayName}, {profile.age}
          </AppText>
          <AppText variant="caption" tone="muted">
            {locationLine(profile)}
          </AppText>
        </View>
      </Pressable>
      <View style={styles.status}>
        <AppText variant="label" tone={accepted ? 'primary' : 'muted'}>
          {accepted ? 'Te interesa · Esperando su respuesta' : 'Descartada'}
        </AppText>
        {accepted ? (
          <AppText variant="caption" tone="muted">
            En la demo no hay respuesta de la otra persona, y esto no es un match.
          </AppText>
        ) : null}
      </View>
      {!accepted ? (
        <View style={styles.actions}>
          <Button
            label="Recuperar"
            variant="soft"
            disabled={busy}
            onPress={onRecover}
            accessibilityLabel={`Recuperar a ${profile.displayName} en Nuevas`}
            style={styles.flex}
          />
          <Button
            label="Me interesa"
            variant="secondary"
            disabled={busy}
            onPress={onAccept}
            accessibilityLabel={`Me interesa ${profile.displayName}`}
            style={styles.flex}
          />
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    gap: spacing.md,
    paddingVertical: spacing.lg,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
  flex: { flex: 1 },
  top: { flexDirection: 'row', gap: spacing.md, alignItems: 'center', minHeight: MIN_TOUCH },
  avatar: { width: 56, height: 56 },
  status: { gap: spacing.xxs },
  actions: { flexDirection: 'row', gap: spacing.sm },
});
