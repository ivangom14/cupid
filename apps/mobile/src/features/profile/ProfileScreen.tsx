import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Alert, Platform, StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  Card,
  Chip,
  ErrorState,
  Portrait,
  Screen,
  ScreenHeader,
  SimulatedTag,
  StatTile,
  ToggleRow,
} from '@/components';
import { colors, radii, spacing } from '@/design';
import { intentLabel, toggleRole, type Role } from '@/domain';
import { useSession } from '@/session/SessionProvider';

import { useMe } from './hooks';

const AVATAR = 96;

export function ProfileScreen() {
  const router = useRouter();
  const me = useMe();
  const { roles, setRoles, activity, resetDemo } = useSession();
  const [confirming, setConfirming] = useState(false);

  const isCupid = roles.includes('cupid');
  const isCandidate = roles.includes('candidate');
  const onlyOne = roles.length === 1;

  const toggle = (role: Role) => (enabled: boolean) => {
    const next = toggleRole(roles, role, enabled);
    if (next) void setRoles(next);
  };

  const doReset = async () => {
    setConfirming(false);
    await resetDemo();
    router.replace('/welcome');
  };

  const askReset = () => {
    if (Platform.OS === 'web') {
      setConfirming(true);
      return;
    }
    Alert.alert(
      '¿Reiniciar la demo?',
      'Se borrarán tu actividad, tus modos y tus respuestas de esta demo.',
      [
        { text: 'Cancelar', style: 'cancel' },
        { text: 'Reiniciar', style: 'destructive', onPress: () => void doReset() },
      ],
    );
  };

  return (
    <Screen header={<ScreenHeader title="Perfil" />}>
      {me.isPending ? (
        <View
          style={styles.skeleton}
          accessibilityRole="progressbar"
          accessibilityLabel="Cargando perfil…"
        />
      ) : me.isError ? (
        <ErrorState onRetry={() => void me.refetch()} />
      ) : (
        <Card style={styles.headerCard} testID="profile-header">
          <View style={styles.avatar}>
            <Portrait
              spec={me.data.portrait}
              name={me.data.displayName}
              crop="head"
              radius={radii.pill}
              style={StyleSheet.absoluteFill}
            />
          </View>
          <View style={styles.center}>
            <AppText variant="h1" accessibilityRole="header" style={styles.centerText}>
              {me.data.displayName}, {me.data.age}
            </AppText>
            <AppText variant="bodyStrong" tone="muted">
              {me.data.city}
            </AppText>
            {me.data.relationshipIntent ? (
              <View style={styles.selfCenter}>
                <Chip label={intentLabel(me.data.relationshipIntent)} tone="accent" size="sm" />
              </View>
            ) : null}
          </View>
          <AppText variant="body" style={styles.centerText}>
            {me.data.bio}
          </AppText>
          <View style={styles.chips}>
            {me.data.interests.map((i) => (
              <Chip key={i} label={i} size="sm" />
            ))}
          </View>
          <View style={styles.selfCenter}>
            <SimulatedTag label="Ejemplo" />
          </View>
        </Card>
      )}

      <View style={styles.section}>
        <AppText variant="h2" accessibilityRole="header">
          Mis modos
        </AppText>
        <ToggleRow
          icon="sparkles"
          title="Cupido"
          description="Evalúa parejas y ayuda a otros"
          value={isCupid}
          disabled={onlyOne && isCupid}
          onValueChange={toggle('cupid')}
          testID="toggle-cupid"
        />
        <ToggleRow
          icon="people"
          title="Busco pareja"
          description="Recibe propuestas de la comunidad"
          value={isCandidate}
          disabled={onlyOne && isCandidate}
          onValueChange={toggle('candidate')}
          testID="toggle-candidate"
        />
        {onlyOne ? (
          <AppText variant="caption" tone="muted" accessibilityLiveRegion="polite">
            Necesitas al menos un modo activo.
          </AppText>
        ) : null}
        <AppText variant="caption" tone="muted">
          Si desactivas Busco pareja, puedes seguir jugando como Cupido y dejas de aparecer como
          candidato.
        </AppText>
      </View>

      {/* Mi impacto. Futuro: niveles e insignias se añadirán aquí (no implementados en la Fase 1B). */}
      <View style={styles.section}>
        <AppText variant="h2" accessibilityRole="header">
          Mi impacto
        </AppText>
        {isCupid ? (
          <View style={styles.block} testID="impact-local">
            <AppText variant="label">Tu actividad en esta demo</AppText>
            <View style={styles.row}>
              <StatTile
                tag="local"
                icon="people-outline"
                value={activity.evaluated}
                label="Parejas evaluadas"
              />
              <StatTile
                tag="local"
                icon="sparkles-outline"
                value={activity.fit}
                label="Flechas positivas"
              />
            </View>
            <View style={styles.row}>
              <StatTile
                tag="local"
                icon="help-circle-outline"
                value={activity.unsure}
                label="Dudas"
              />
              <StatTile
                tag="local"
                icon="play-skip-forward"
                value={activity.skipped}
                label="Saltadas"
              />
            </View>
          </View>
        ) : null}
        {isCandidate && me.data ? (
          <View style={styles.block} testID="impact-example">
            <AppText variant="label">Como candidato (ejemplo)</AppText>
            <View style={styles.row}>
              <StatTile
                tag="example"
                value={me.data.stats.recommendationsReceived}
                label="Recomendaciones recibidas"
              />
              <StatTile
                tag="example"
                value={me.data.stats.proposalsAccepted}
                label="Propuestas aceptadas"
              />
            </View>
          </View>
        ) : null}
      </View>

      {confirming ? (
        <Card style={styles.confirm} testID="reset-confirm">
          <AppText variant="title" accessibilityRole="alert">
            ¿Reiniciar la demo?
          </AppText>
          <AppText variant="body" tone="muted">
            Se borrarán tu actividad, tus modos y tus respuestas de esta demo.
          </AppText>
          <View style={styles.row}>
            <Button
              label="Cancelar"
              variant="secondary"
              onPress={() => setConfirming(false)}
              style={styles.flex}
            />
            <Button
              label="Sí, reiniciar"
              variant="primary"
              onPress={() => void doReset()}
              style={styles.flex}
            />
          </View>
        </Card>
      ) : (
        <Button label="Reiniciar demo" variant="secondary" icon="refresh" onPress={askReset} />
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  skeleton: { height: 280, borderRadius: radii.lg, backgroundColor: colors.border },
  headerCard: { alignItems: 'center', gap: spacing.md },
  avatar: { width: AVATAR, height: AVATAR, borderRadius: radii.pill, overflow: 'hidden' },
  center: { alignItems: 'center', gap: spacing.xs },
  selfCenter: { alignSelf: 'center' },
  centerText: { textAlign: 'center' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm, justifyContent: 'center' },
  section: { gap: spacing.md },
  block: { gap: spacing.sm },
  row: { flexDirection: 'row', gap: spacing.sm },
  confirm: { gap: spacing.md },
});
