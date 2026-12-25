import { Linking, StyleSheet } from 'react-native';

import { AppText, Button, Card } from '@/components';
import { spacing } from '@/design';
import { useDevicePush } from '@/push/useDevicePush';
import { useAuth } from '@/session/authContext';

import { useDevices, useNotificationsRepository } from './hooks';

export const PUSH_TEXT = {
  web: 'Las notificaciones push no están disponibles en el navegador; las verás en el centro de notificaciones.',
  unsupported: 'Esta versión de la app no puede recibir notificaciones push.',
  server: 'El servidor aún no envía notificaciones push.',
  explain:
    'Te avisaremos en el teléfono de conexiones nuevas, mensajes y avisos de seguridad, aunque tengas la app cerrada. El sistema te pedirá permiso y puedes cambiarlo cuando quieras.',
  denied:
    'Las notificaciones están desactivadas para cupii. Para activarlas, abre Ajustes del sistema › cupii › Notificaciones.',
  granted: 'Activadas en este dispositivo.',
};

/** «En este dispositivo»: permiso del sistema y disponibilidad real del push. */
export function DevicePushSection() {
  const repo = useNotificationsRepository();
  const { account } = useAuth();
  const { support, state, activate } = useDevicePush(repo, account?.id ?? null);
  const devices = useDevices();

  let content;
  if (support === 'web') content = <AppText tone="muted">{PUSH_TEXT.web}</AppText>;
  else if (support !== 'supported') {
    content = <AppText tone="muted">{PUSH_TEXT.unsupported}</AppText>;
  } else if (devices.data && !devices.data.pushAvailable) {
    content = <AppText tone="muted">{PUSH_TEXT.server}</AppText>;
  } else if (!state) {
    content = <AppText tone="muted">Comprobando el permiso…</AppText>;
  } else if (state.permission === 'granted' || state.permission === 'provisional') {
    content = <AppText variant="bodyStrong">{PUSH_TEXT.granted}</AppText>;
  } else if (state.permission === 'denied' && !state.canAskAgain) {
    content = (
      <>
        <AppText tone="muted">{PUSH_TEXT.denied}</AppText>
        <Button
          label="Abrir Ajustes"
          variant="soft"
          onPress={() => void Linking.openSettings()}
          testID="push-open-settings"
        />
      </>
    );
  } else {
    content = (
      <>
        <AppText tone="muted">{PUSH_TEXT.explain}</AppText>
        <Button
          label="Activar notificaciones"
          onPress={() => void activate()}
          testID="push-activate"
        />
      </>
    );
  }

  return (
    <Card style={styles.card} testID="device-push">
      <AppText variant="title" accessibilityRole="header">
        En este dispositivo
      </AppText>
      {content}
    </Card>
  );
}

const styles = StyleSheet.create({ card: { gap: spacing.sm } });
