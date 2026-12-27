import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  Chip,
  EmptyState,
  ErrorState,
  LoadingState,
  PhotoGallery,
} from '@/components';
import { colors, PHOTO_ASPECT, radii, spacing, strokes } from '@/design';
import { ConnectionsError } from '@/domain/connections';
import { ConnectionError } from '@/domain/profile';
import { matchTarget } from '@/domain/safety';
import { RecommendationFeedback } from '@/features/reputation/RecommendationFeedback';
import { SafetyMenu } from '@/features/safety/SafetyMenu';

import { ConnectionsFrame, connectedSince } from './ConnectionsScreen';
import { useConnection, useConnectionsRepository, useEndConnection } from './hooks';

/**
 * Detalle de una conexión (`/connections/[id]`): perfil autorizado de la otra persona, «Chispas en
 * común» y «Finalizar conexión» (con confirmación; unilateral y sin decir quién la finalizó).
 * «Enviar mensaje» (Fase 9) solo si el servidor dice que el chat está disponible (match accesible).
 */
export function ConnectionDetailScreen({ id }: { id: string }) {
  const router = useRouter();
  const repo = useConnectionsRepository();
  const query = useConnection(id);
  const end = useEndConnection();
  const [confirming, setConfirming] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  const data = query.data;
  const profile = data?.profile ?? null;
  const gone =
    (query.error instanceof ConnectionsError && query.error.code === 'match_not_found') ||
    (data !== undefined &&
      data.status !== 'restricted' &&
      (data.status !== 'active' || profile === null));
  const restricted = data?.status === 'restricted';

  const finish = () => {
    setFailure(null);
    end.mutate(id, {
      onSuccess: () => router.replace('/connections'),
      onError: (error) =>
        setFailure(
          error instanceof ConnectionError
            ? 'Sin conexión con el servidor. Inténtalo de nuevo.'
            : 'No se pudo finalizar la conexión. Inténtalo de nuevo.',
        ),
    });
  };

  let body;
  if (!repo) {
    body = <EmptyState title="Las conexiones son de las cuentas" />;
  } else if (query.isPending) body = <LoadingState label="Cargando la conexión…" />;
  else if (gone) {
    body = (
      <EmptyState
        title="Esta conexión ya no está disponible"
        actionLabel="Ver mis conexiones"
        onAction={() => router.replace('/connections')}
      />
    );
  } else if (restricted) {
    body = (
      <EmptyState
        title="El contacto está limitado ahora mismo"
        message="La conexión se conserva. Puedes consultar tus medidas en el Centro de seguridad."
        actionLabel="Ver mis medidas"
        onAction={() => router.push('/safety/measures')}
      />
    );
  } else if (query.isError || !data || !profile) {
    body = (
      <ErrorState
        message="No hemos podido cargar la conexión."
        onRetry={() => void query.refetch()}
      />
    );
  } else {
    body = (
      <View style={styles.body} testID="connection-detail">
        <PhotoGallery profile={profile} radius={radii.lg} style={styles.photo} />
        <View style={styles.head}>
          <AppText variant="h1" accessibilityRole="header">
            {profile.displayName}, {profile.age}
          </AppText>
          {profile.city ? <AppText tone="muted">{profile.city}</AppText> : null}
          {profile.occupation ? <AppText tone="muted">{profile.occupation}</AppText> : null}
          <AppText variant="caption" tone="subtle">
            Conectados el {connectedSince(data.createdAt)}
          </AppText>
        </View>
        {profile.bio ? <AppText>{profile.bio}</AppText> : null}
        {profile.prompts.map((p) => (
          <View key={p.id}>
            <AppText variant="caption" tone="muted">
              {p.question}
            </AppText>
            <AppText variant="h2">{p.answer}</AppText>
          </View>
        ))}
        {data.sparks.length > 0 ? (
          <View style={styles.section}>
            <AppText variant="overline" tone="subtle" accessibilityRole="header">
              Chispas en común
            </AppText>
            <View style={styles.chips}>
              {data.sparks.map((s) => (
                <Chip key={`${s.kind}:${s.label}`} label={s.label} />
              ))}
            </View>
          </View>
        ) : null}
        {profile.interests.length > 0 ? (
          <View style={styles.section}>
            <AppText variant="overline" tone="subtle" accessibilityRole="header">
              Intereses
            </AppText>
            <View style={styles.chips}>
              {profile.interests.map((i) => (
                <Chip key={i} label={i} />
              ))}
            </View>
          </View>
        ) : null}
        <RecommendationFeedback matchId={id} />
      </View>
    );
  }

  const footer =
    data && profile && !gone ? (
      confirming ? (
        <View style={styles.confirm} accessibilityRole="alert" testID="end-confirm">
          <AppText variant="bodyStrong">¿Finalizar la conexión con {profile.displayName}?</AppText>
          <AppText variant="caption" tone="muted">
            Dejará de aparecer en tus conexiones y no se puede recuperar. No le diremos quién la ha
            finalizado.
          </AppText>
          {failure ? (
            <AppText variant="caption" tone="primary" testID="end-failure">
              {failure}
            </AppText>
          ) : null}
          <View style={styles.actions}>
            <Button
              label="Cancelar"
              variant="ghost"
              disabled={end.isPending}
              style={styles.flex}
              onPress={() => {
                setConfirming(false);
                setFailure(null);
              }}
            />
            <Button
              label="Finalizar"
              variant="danger"
              loading={end.isPending}
              style={styles.flex}
              onPress={finish}
              testID="end-confirm-button"
            />
          </View>
        </View>
      ) : (
        <>
          {data.chatAvailable ? (
            <Button
              label="Enviar mensaje"
              icon="chatbubble-ellipses-outline"
              size="lg"
              onPress={() => router.push(`/chat/${id}`)}
              testID="send-message"
            />
          ) : null}
          <Button
            label="Finalizar conexión"
            variant="secondary"
            onPress={() => setConfirming(true)}
            testID="end-connection"
          />
        </>
      )
    ) : undefined;

  return (
    <ConnectionsFrame
      title="Conexión"
      footer={footer}
      testID="connection-screen"
      headerAction={
        data && profile && !gone && !restricted ? (
          <SafetyMenu
            targets={[matchTarget(id, profile.displayName)]}
            label="Más opciones de la conexión"
            testID="connection-safety-menu"
            extraItems={[
              {
                label: 'Finalizar conexión',
                onPress: () => setConfirming(true),
                testID: 'safety-end-connection',
              },
            ]}
            onFinished={() => router.replace('/connections')}
          />
        ) : undefined
      }
    >
      {body}
    </ConnectionsFrame>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  body: { gap: spacing.lg },
  photo: {
    width: '100%',
    aspectRatio: PHOTO_ASPECT,
    borderWidth: strokes.bold,
    borderColor: colors.stroke,
    borderRadius: radii.lg,
  },
  head: { gap: spacing.xxs },
  section: { gap: spacing.sm },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  confirm: {
    gap: spacing.sm,
    backgroundColor: colors.lilac,
    borderRadius: radii.xl,
    padding: spacing.md,
  },
  actions: { flexDirection: 'row', gap: spacing.sm },
});
