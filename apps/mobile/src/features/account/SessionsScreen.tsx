import { StyleSheet, View } from 'react-native';

import {
  AppText,
  Button,
  Card,
  Chip,
  ErrorState,
  FieldErrorText,
  LoadingState,
} from '@/components';
import { spacing } from '@/design';
import type { SessionInfo } from '@/contracts/api.generated';
import { useAsync } from '@/features/auth/useAsync';
import { useSubmit } from '@/features/auth/useSubmit';
import { useAuth } from '@/session/authContext';

import { AccountPage } from './AccountPage';

const CLIENT_LABEL: Record<SessionInfo['clientType'], string> = {
  native: 'App móvil',
  web: 'Navegador',
};

const dateText = (iso: string) =>
  new Date(iso).toLocaleString('es-ES', { dateStyle: 'medium', timeStyle: 'short' });

/** Sesiones activas (`/account/sessions`). */
export function SessionsScreen() {
  const { listSessions, revokeSession, revokeOtherSessions } = useAuth();
  const list = useAsync(listSessions);
  const { busy, error, run } = useSubmit();
  const sessions = list.data ?? [];
  const others = sessions.filter((s) => !s.current);

  const revoke = async (id: string) => {
    const r = await run(() => revokeSession(id));
    if (r.ok) await list.reload();
  };
  const revokeAll = async () => {
    const r = await run(revokeOtherSessions);
    if (r.ok) await list.reload();
  };

  return (
    <AccountPage title="Sesiones activas" testID="sessions-screen">
      <AppText variant="body" tone="muted">
        Estos son los dispositivos donde has iniciado sesión. Cierra los que no reconozcas.
      </AppText>
      {list.loading ? (
        <LoadingState label="Cargando sesiones…" />
      ) : list.error ? (
        <ErrorState message={list.error} onRetry={() => void list.reload()} />
      ) : (
        <View style={styles.list}>
          {sessions.map((s) => (
            <Card key={s.id} style={styles.card} testID={`session-${s.id}`}>
              <View style={styles.row}>
                <AppText variant="bodyStrong">
                  {s.deviceLabel ?? CLIENT_LABEL[s.clientType]}
                </AppText>
                {s.current ? <Chip label="Este dispositivo" tone="primary" size="sm" /> : null}
              </View>
              <AppText variant="caption" tone="muted">
                {CLIENT_LABEL[s.clientType]} · Última actividad {dateText(s.lastSeenAt)}
              </AppText>
              {s.current ? null : (
                <Button
                  label="Cerrar esta sesión"
                  variant="secondary"
                  disabled={busy}
                  onPress={() => void revoke(s.id)}
                  testID={`revoke-${s.id}`}
                />
              )}
            </Card>
          ))}
          {others.length > 0 ? (
            <Button
              label="Cerrar las demás sesiones"
              variant="soft"
              loading={busy}
              onPress={() => void revokeAll()}
              testID="revoke-others"
            />
          ) : (
            <AppText variant="caption" tone="muted" testID="no-others">
              No hay otras sesiones abiertas.
            </AppText>
          )}
          <FieldErrorText message={error} testID="sessions-error" />
        </View>
      )}
    </AccountPage>
  );
}

const styles = StyleSheet.create({
  list: { gap: spacing.md },
  card: { gap: spacing.sm },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
});
