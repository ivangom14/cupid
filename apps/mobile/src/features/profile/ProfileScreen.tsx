import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import {
  Avatar,
  Button,
  Card,
  Chip,
  ErrorState,
  LoadingState,
  Screen,
  SimulatedBadge,
  StatTile,
} from '@/components';
import { colors, MIN_TOUCH, radii, spacing, typography } from '@/design';
import { MODE_CHOICES, type ModeChoice, type Role } from '@/domain';
import { useSession } from '@/session/SessionProvider';

import { useMe } from './hooks';

const MODE_LABELS: Record<ModeChoice, string> = {
  cupid: 'Cupido',
  candidate: 'Buscar pareja',
  both: 'Ambas',
};
const ROLE_LABELS: Record<Role, string> = { cupid: 'Cupido', candidate: 'Busco pareja' };

export function ProfileScreen() {
  const router = useRouter();
  const me = useMe();
  const { roles, mode, setMode, resetDemo, evaluationsThisSession } = useSession();

  const reset = async () => {
    await resetDemo();
    router.replace('/welcome');
  };

  return (
    <Screen>
      <View style={styles.header}>
        <Text style={styles.title} accessibilityRole="header">
          Perfil
        </Text>
        <SimulatedBadge />
      </View>

      {me.isPending ? (
        <LoadingState label="Cargando perfil…" />
      ) : me.isError ? (
        <ErrorState onRetry={() => void me.refetch()} />
      ) : (
        <Card style={styles.gap}>
          <View style={styles.top}>
            <Avatar name={me.data.displayName} seed={7} variant="small" />
            <View style={styles.flex}>
              <Text style={styles.name}>
                {me.data.displayName}, {me.data.age}
              </Text>
              <Text style={styles.meta}>{me.data.city} · Perfil ficticio</Text>
            </View>
          </View>
          <Text style={styles.body}>{me.data.bio}</Text>
          <View style={styles.row}>
            {me.data.interests.map((i) => (
              <Chip key={i} label={i} />
            ))}
          </View>
          <Text style={styles.label}>Estadísticas</Text>
          <View style={styles.row}>
            <StatTile
              value={me.data.stats.evaluations + evaluationsThisSession}
              label="Parejas evaluadas"
              simulated
            />
            <StatTile
              value={me.data.stats.recommendationsReceived}
              label="Propuestas recibidas"
              simulated
            />
            <StatTile
              value={me.data.stats.proposalsAccepted}
              label="Propuestas aceptadas"
              simulated
            />
          </View>
        </Card>
      )}

      <Card style={styles.gap}>
        <Text style={styles.h2}>Tus roles activos</Text>
        <View style={styles.row} testID="active-roles">
          {roles.map((r) => (
            <Chip key={r} label={ROLE_LABELS[r]} tone="accent" />
          ))}
        </View>
        <Text style={styles.label}>Cambiar de modo</Text>
        <View style={styles.segmented} accessibilityRole="radiogroup">
          {MODE_CHOICES.map((c) => {
            const selected = mode === c;
            return (
              <Pressable
                key={c}
                accessibilityRole="radio"
                accessibilityLabel={`Modo ${MODE_LABELS[c]}`}
                accessibilityState={{ selected }}
                onPress={() => void setMode(c)}
                style={[styles.segment, selected && styles.segmentSelected]}
              >
                <Text style={[styles.segmentText, selected && styles.segmentTextSelected]}>
                  {MODE_LABELS[c]}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </Card>

      <Button label="Reiniciar demo" variant="secondary" onPress={() => void reset()} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { gap: spacing.sm },
  title: { ...typography.h1, color: colors.ink },
  gap: { gap: spacing.md },
  flex: { flex: 1 },
  top: { flexDirection: 'row', gap: spacing.md, alignItems: 'center' },
  name: { ...typography.h2, color: colors.ink },
  meta: { ...typography.caption, color: colors.inkMuted },
  body: { ...typography.body, color: colors.ink },
  h2: { ...typography.h2, color: colors.ink },
  label: { ...typography.label, color: colors.ink },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  segmented: {
    flexDirection: 'row',
    backgroundColor: colors.primarySoft,
    borderRadius: radii.pill,
    padding: 4,
  },
  segment: {
    flex: 1,
    minHeight: MIN_TOUCH,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: radii.pill,
  },
  segmentSelected: { backgroundColor: colors.primary },
  segmentText: { ...typography.label, color: colors.primary },
  segmentTextSelected: { color: colors.onPrimary },
});
