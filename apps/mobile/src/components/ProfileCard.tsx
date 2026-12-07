/** @deprecated Fase 1: sustituir por las tarjetas nuevas con `Portrait`. */
import { StyleSheet, Text, View } from 'react-native';

import { colors, radii, spacing, typography } from '@/design';
import type { PublicProfile } from '@/domain';

import { Avatar } from './Avatar';
import { Card } from './Card';
import { Chip } from './Chip';

interface Props {
  profile: PublicProfile;
  testID?: string;
  /** Narrow layout for showing two profiles side by side. */
  compact?: boolean;
}

const COMPACT_INTERESTS = 3;

export function ProfileCard({ profile, testID, compact = false }: Props) {
  const interests = compact ? profile.interests.slice(0, COMPACT_INTERESTS) : profile.interests;
  return (
    <Card style={[styles.card, compact && styles.compactCard]} testID={testID}>
      <View>
        <Avatar
          name={profile.displayName}
          seed={profile.avatarSeed}
          variant={compact ? 'compact' : 'hero'}
        />
        <View style={styles.fictional}>
          <Text style={styles.fictionalText}>Perfil ficticio</Text>
        </View>
      </View>
      <View style={styles.head}>
        <Text style={[styles.name, compact && styles.compactName]} accessibilityRole="header">
          {profile.displayName}, {profile.age}
        </Text>
        <Text style={styles.meta}>
          {profile.city}
          {profile.occupation ? `${compact ? '\n' : ' · '}${profile.occupation}` : ''}
        </Text>
      </View>
      <Text
        style={[styles.bio, compact && styles.compactBio]}
        numberOfLines={compact ? 4 : undefined}
      >
        {profile.bio}
      </Text>
      <View style={styles.chips}>
        {interests.map((i) => (
          <Chip key={i} label={i} />
        ))}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.md },
  compactCard: { flex: 1, gap: spacing.sm, padding: spacing.sm + 2 },
  compactName: { fontSize: 16, lineHeight: 21 },
  compactBio: { fontSize: 13.5, lineHeight: 19 },
  fictional: {
    position: 'absolute',
    top: spacing.sm,
    left: spacing.sm,
    backgroundColor: 'rgba(23,19,58,0.72)',
    borderRadius: radii.pill,
    paddingHorizontal: spacing.sm + 2,
    paddingVertical: 3,
  },
  fictionalText: { color: colors.onPrimary, fontSize: 11.5, fontWeight: '800' },
  head: { gap: 2 },
  name: { ...typography.h2, color: colors.ink },
  meta: { ...typography.caption, color: colors.inkMuted },
  bio: { ...typography.body, color: colors.ink },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
});
