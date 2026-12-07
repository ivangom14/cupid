import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card, Portrait } from '@/components';
import { colors, radii, spacing } from '@/design';
import type { Recommendation } from '@/domain';

import { locationLine } from './RecommendationCard';

interface Props {
  recommendation: Recommendation;
  busy?: boolean;
  onOpenProfile: () => void;
  onAccept: () => void;
}

/** Propuesta ya revisada. Todo es local: en la demo la otra persona nunca responde. */
export function ReviewedRow({ recommendation: r, busy, onOpenProfile, onAccept }: Props) {
  const { profile } = r;
  const accepted = r.status === 'accepted';
  return (
    <Card style={styles.card} testID={`reviewed-${r.id}`}>
      <View style={styles.top}>
        <View style={styles.avatar}>
          <Portrait
            spec={profile.portraits[0]!}
            name={profile.displayName}
            crop="head"
            radius={radii.pill}
            style={StyleSheet.absoluteFill}
          />
        </View>
        <View style={styles.flex}>
          <AppText variant="title" numberOfLines={1}>
            {profile.displayName}, {profile.age}
          </AppText>
          <AppText variant="caption" tone="muted">
            {locationLine(profile)}
          </AppText>
        </View>
      </View>
      <View style={[styles.status, accepted ? styles.accepted : styles.dismissed]}>
        <AppText variant="label" style={{ color: accepted ? colors.primary : colors.inkMuted }}>
          {accepted ? 'Te interesa · Esperando su respuesta' : 'Descartada'}
        </AppText>
        {accepted ? (
          <AppText variant="caption" tone="muted">
            En la demo no hay respuesta de la otra persona.
          </AppText>
        ) : null}
      </View>
      <View style={styles.actions}>
        <Button
          label="Ver perfil"
          variant="soft"
          onPress={onOpenProfile}
          accessibilityLabel={`Ver perfil de ${profile.displayName}`}
          style={styles.flex}
        />
        {!accepted ? (
          <Button
            label="Me interesa"
            variant="secondary"
            disabled={busy}
            onPress={onAccept}
            accessibilityLabel={`Cambiar a Me interesa: ${profile.displayName}`}
            style={styles.flex}
          />
        ) : null}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.md },
  flex: { flex: 1 },
  top: { flexDirection: 'row', gap: spacing.md, alignItems: 'center' },
  avatar: { width: 56, height: 56, borderRadius: radii.pill, overflow: 'hidden' },
  status: { borderRadius: radii.md, padding: spacing.md, gap: 2 },
  accepted: { backgroundColor: colors.primarySoft },
  dismissed: { backgroundColor: colors.border },
  actions: { flexDirection: 'row', gap: spacing.sm },
});
