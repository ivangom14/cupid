import { StyleSheet, Text, View } from 'react-native';

import { Avatar, Button, Card, Chip } from '@/components';
import { colors, radii, spacing, typography } from '@/design';
import type { Recommendation } from '@/domain';

interface Props {
  recommendation: Recommendation;
  busy?: boolean;
  onRespond: (decision: 'accepted' | 'dismissed') => void;
}

export function supportText({ supporters, evaluations }: Recommendation['communitySupport']) {
  return `${supporters} de ${evaluations} Cupidos creen que encajáis`;
}

export function RecommendationCard({ recommendation: r, busy, onRespond }: Props) {
  const { profile, communitySupport } = r;
  return (
    <Card style={styles.card} testID={`rec-${r.id}`}>
      <View style={styles.top}>
        <Avatar name={profile.displayName} seed={profile.avatarSeed} variant="small" />
        <View style={styles.flex}>
          <Text style={styles.name}>
            {profile.displayName}, {profile.age}
          </Text>
          <Text style={styles.meta}>
            {profile.city}
            {profile.occupation ? ` · ${profile.occupation}` : ''}
          </Text>
          <Text style={styles.fictional}>Perfil ficticio</Text>
        </View>
      </View>
      <Text style={styles.bio}>{profile.bio}</Text>
      <View style={styles.reasons}>
        <Text style={styles.label}>Por qué os proponen</Text>
        {r.affinityReasons.map((a) => (
          <Text key={a} style={styles.body}>
            • {a}
          </Text>
        ))}
      </View>
      <View style={styles.support}>
        <View style={styles.supportHead}>
          <Text style={styles.supportText}>{supportText(communitySupport)}</Text>
          {communitySupport.isSimulated ? <Chip label="Simulado" tone="accent" /> : null}
        </View>
        <Text style={styles.disclaimer}>
          El apoyo comunitario es una opinión de la comunidad, no una predicción de compatibilidad.
        </Text>
      </View>
      {r.status === 'pending' ? (
        <View style={styles.actions}>
          <Button
            label="Me interesa"
            disabled={busy}
            onPress={() => onRespond('accepted')}
            style={styles.flex}
          />
          <Button
            label="Descartar"
            variant="secondary"
            disabled={busy}
            onPress={() => onRespond('dismissed')}
            style={styles.flex}
          />
        </View>
      ) : (
        <View style={styles.status} accessibilityLiveRegion="polite">
          <Text style={styles.statusText}>
            Aceptada — esperando respuesta de la otra persona (simulado)
          </Text>
        </View>
      )}
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.md },
  flex: { flex: 1 },
  top: { flexDirection: 'row', gap: spacing.md, alignItems: 'center' },
  name: { ...typography.h2, color: colors.ink },
  meta: { ...typography.caption, color: colors.inkMuted },
  fictional: { ...typography.caption, color: '#A8400F', fontWeight: '800' },
  bio: { ...typography.body, color: colors.ink },
  reasons: { gap: 2 },
  label: { ...typography.label, color: colors.ink },
  body: { ...typography.body, color: colors.ink },
  support: {
    backgroundColor: colors.primarySoft,
    borderRadius: radii.md,
    padding: spacing.md,
    gap: spacing.xs,
  },
  supportHead: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm, alignItems: 'center' },
  supportText: { ...typography.label, color: colors.primary },
  disclaimer: { ...typography.caption, color: colors.inkMuted },
  actions: { flexDirection: 'row', gap: spacing.sm },
  status: { backgroundColor: colors.successSoft, borderRadius: radii.md, padding: spacing.md },
  statusText: { ...typography.label, color: '#0B7A5A' },
});
