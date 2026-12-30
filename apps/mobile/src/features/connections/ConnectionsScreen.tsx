import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  ProfilePhoto,
  Screen,
} from '@/components';
import { colors, MIN_TOUCH, radii, spacing } from '@/design';
import type { ConnectionSummary } from '@/domain/connections';

import { useConnectionList, useConnectionsRepository } from './hooks';

const MONTHS = [
  'enero',
  'febrero',
  'marzo',
  'abril',
  'mayo',
  'junio',
  'julio',
  'agosto',
  'septiembre',
  'octubre',
  'noviembre',
  'diciembre',
];

/** `2026-12-19T10:00:00Z` → «19 de diciembre de 2026» (solo fecha; sin hora ni «última conexión»). */
export function connectedSince(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return `${d.getUTCDate()} de ${MONTHS[d.getUTCMonth()]} de ${d.getUTCFullYear()}`;
}

/** Marco común de «Mis conexiones» y del detalle: botón de volver y título. */
export function ConnectionsFrame({
  title,
  children,
  footer,
  headerAction,
  testID,
}: {
  title: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
  /** Acción discreta a la derecha de «Atrás» (menú «⋯» de seguridad en el detalle). */
  headerAction?: React.ReactNode;
  testID?: string;
}) {
  const router = useRouter();
  const back = () => (router.canGoBack() ? router.back() : router.replace('/profile'));
  return (
    <Screen
      testID={testID}
      footer={footer}
      header={
        <View style={styles.header}>
          <View style={styles.headerRow}>
            <Button
              label="Atrás"
              variant="ghost"
              icon="chevron-back"
              onPress={back}
              testID="connections-back"
            />
            {headerAction}
          </View>
          <AppText variant="h1" accessibilityRole="header">
            {title}
          </AppText>
        </View>
      }
    >
      {children}
    </Screen>
  );
}

function Row({ connection, onOpen }: { connection: ConnectionSummary; onOpen: () => void }) {
  const { profile } = connection;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Conexión con ${profile.displayName}`}
      onPress={onOpen}
      style={styles.row}
      testID={`connection-${connection.id}`}
    >
      <ProfilePhoto profile={profile} crop="head" radius={radii.pill} style={styles.avatar} />
      <View style={styles.flex}>
        <AppText variant="title" numberOfLines={1}>
          {profile.displayName}, {profile.age}
        </AppText>
        {profile.city ? (
          <AppText variant="caption" tone="muted">
            {profile.city}
          </AppText>
        ) : null}
        <AppText variant="caption" tone="subtle">
          Conectados el {connectedSince(connection.createdAt)}
        </AppText>
      </View>
    </Pressable>
  );
}

/**
 * «Mis conexiones» (`/connections`): personas con las que se conectó por aceptación mutua. Solo
 * nombre, edad, ciudad y foto. Sin mensajes, última actividad ni estado en línea (el chat llega
 * en una fase posterior).
 */
export function ConnectionsScreen() {
  const router = useRouter();
  const repo = useConnectionsRepository();
  const query = useConnectionList();
  const items = query.data?.pages.flatMap((p) => p.items) ?? [];
  let body;
  if (!repo) {
    body = (
      <EmptyState
        title="No disponible ahora"
        message="No podemos mostrar tus conexiones en este momento. Inténtalo de nuevo más tarde."
      />
    );
  } else if (query.isPending) body = <LoadingState label="Cargando tus conexiones…" />;
  else if (query.isError) {
    body = (
      <ErrorState
        message="No hemos podido cargar tus conexiones."
        onRetry={() => void query.refetch()}
      />
    );
  } else if (items.length === 0) {
    body = (
      <EmptyState
        title="Aún no tienes conexiones"
        message="Cuando os interese a los dos, la conexión aparecerá aquí."
        actionLabel="Ir a Para ti"
        onAction={() => router.push('/recommendations')}
      />
    );
  } else {
    body = (
      <View>
        {items.map((c) => (
          <Row key={c.id} connection={c} onOpen={() => router.push(`/connections/${c.id}`)} />
        ))}
        {query.hasNextPage ? (
          <Button
            label="Ver más"
            variant="soft"
            loading={query.isFetchingNextPage}
            onPress={() => void query.fetchNextPage()}
          />
        ) : null}
      </View>
    );
  }
  return (
    <ConnectionsFrame title="Mis conexiones" testID="connections-screen">
      {body}
    </ConnectionsFrame>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  header: { gap: spacing.xs, alignItems: 'stretch' },
  headerRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    minHeight: MIN_TOUCH,
    paddingVertical: spacing.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
  avatar: { width: spacing.huge + spacing.xl, height: spacing.huge + spacing.xl },
});
