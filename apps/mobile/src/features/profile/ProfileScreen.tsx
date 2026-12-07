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
  FlechazoMark,
  StatTile,
  ToggleRow,
} from '@/components';
import { colors, radii, spacing } from '@/design';
import { intentLabel, toggleRole, type Role } from '@/domain';
import { useSession } from '@/session/SessionProvider';

import { useRecommendations } from '@/features/recommendations/hooks';

import { useMe } from './hooks';

const AVATAR = 80;

export function ProfileScreen() {
  const router = useRouter();
  const me = useMe();
  const { roles, setRoles, activity, resetDemo } = useSession();
  const recs = useRecommendations();
  const [confirming, setConfirming] = useState(false);
  const accepted = recs.data?.filter((r) => r.status === 'accepted').length ?? 0;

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
        <View style={styles.header} testID="profile-header">
          <View style={styles.headerTop}>
            <View style={styles.avatar}>
              <Portrait
                spec={me.data.portrait}
                name={me.data.displayName}
                crop="head"
                radius={radii.pill}
                style={StyleSheet.absoluteFill}
              />
            </View>
            <View style={styles.headerText}>
              <AppText variant="h1" accessibilityRole="header">
                {me.data.displayName}, {me.data.age}
              </AppText>
              <AppText variant="bodyStrong" tone="muted">
                {me.data.city}
              </AppText>
              <View style={styles.tags}>
                {me.data.relationshipIntent ? (
                  <Chip label={intentLabel(me.data.relationshipIntent)} tone="accent" size="sm" />
                ) : null}
                <SimulatedTag label="Ejemplo" />
              </View>
            </View>
          </View>
          <AppText variant="body">{me.data.bio}</AppText>
          <View style={styles.chips}>
            {me.data.interests.map((i) => (
              <Chip key={i} label={i} size="sm" />
            ))}
          </View>
        </View>
      )}

      <View style={styles.section} testID="activity-section">
        <View style={styles.divider} />
        <AppText variant="h2" accessibilityRole="header">
          Mi actividad como Cupido
        </AppText>
        {isCupid ? (
          <>
            <View style={styles.row}>
              <StatTile
                icon="people-outline"
                value={activity.evaluated}
                label="Parejas evaluadas"
              />
              <StatTile
                leading={<FlechazoMark size={spacing.xl} />}
                value={activity.fit}
                label="Flechazos enviados"
              />
            </View>
            <AppText variant="caption" tone="muted">
              En este dispositivo
            </AppText>
          </>
        ) : (
          <AppText variant="body" tone="muted">
            Activa Cupido en Mis modos para evaluar parejas y ver tu actividad.
          </AppText>
        )}
      </View>

      <View style={styles.section} testID="connections-section">
        <View style={styles.divider} />
        <View style={styles.titleRow}>
          <AppText variant="h2" accessibilityRole="header">
            Mis conexiones
          </AppText>
          <Chip label="Demo" tone="outline" size="sm" />
        </View>
        {isCandidate ? (
          <View style={styles.row}>
            <StatTile
              icon="people-outline"
              value={recs.data ? recs.data.length : '–'}
              label="Recomendaciones recibidas"
            />
            <StatTile
              icon="heart-outline"
              value={recs.data ? accepted : '–'}
              label="Propuestas que me interesan"
            />
          </View>
        ) : (
          <AppText variant="body" tone="muted">
            Activa Busco pareja para recibir propuestas de la comunidad
          </AppText>
        )}
      </View>

      <View style={styles.section}>
        <View style={styles.divider} />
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
          Puedes participar solo como Cupido sin aparecer como candidato: si desactivas Busco
          pareja, dejas de recibir propuestas y de aparecer ante otros.
        </AppText>
      </View>

      <View style={styles.section}>
        <View style={styles.divider} />
        <AppText variant="h2" accessibilityRole="header">
          Configuración
        </AppText>
        <AppText variant="caption" tone="muted">
          Los perfiles, recomendaciones y cifras de conexiones son datos de demostración ficticios.
          Tu actividad se guarda solo en este dispositivo.
        </AppText>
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
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  skeleton: { height: 200, borderRadius: radii.lg, backgroundColor: colors.border },
  header: { gap: spacing.md },
  headerTop: { flexDirection: 'row', alignItems: 'center', gap: spacing.lg },
  headerText: { flex: 1, gap: spacing.xs },
  avatar: { width: AVATAR, height: AVATAR, borderRadius: radii.pill, overflow: 'hidden' },
  tags: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  section: { gap: spacing.md },
  divider: { height: 1, backgroundColor: colors.border },
  titleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  row: { flexDirection: 'row', gap: spacing.sm },
  confirm: { gap: spacing.md },
});
