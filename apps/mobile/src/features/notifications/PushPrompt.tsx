// Tarjeta contextual de una sola vez: explica el beneficio antes de pedir el permiso del sistema.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card } from '@/components';
import { spacing } from '@/design';
import { scopedKey } from '@/data/storageScope';
import { pushSupport } from '@/push/native';
import { useDevicePush } from '@/push/useDevicePush';
import { useAuth } from '@/session/authContext';

import { useDevices, useNotificationsRepository } from './hooks';

export const PROMPT_KEY = 'push.prompt.v1';

function Prompt({ accountId }: { accountId: string }) {
  const repo = useNotificationsRepository();
  const { state, activate } = useDevicePush(repo, accountId);
  const devices = useDevices();
  const key = scopedKey({ kind: 'account', accountId }, PROMPT_KEY);
  const [dismissed, setDismissed] = useState<boolean | null>(null);

  useEffect(() => {
    let active = true;
    AsyncStorage.getItem(key)
      .then((value) => active && setDismissed(value !== null))
      .catch(() => active && setDismissed(true));
    return () => {
      active = false;
    };
  }, [key]);

  if (
    dismissed !== false ||
    !state ||
    state.permission !== 'undetermined' ||
    !state.canAskAgain ||
    !devices.data?.pushAvailable
  ) {
    return null;
  }
  const close = () => {
    setDismissed(true);
    void AsyncStorage.setItem(key, '1').catch(() => undefined);
  };
  return (
    <Card style={styles.card} testID="push-prompt">
      <AppText variant="title" accessibilityRole="header">
        ¿Te avisamos cuando te escriban?
      </AppText>
      <AppText tone="muted">
        Activa las notificaciones para enterarte de los mensajes con la app cerrada. Sin mostrar lo
        que dicen.
      </AppText>
      <View style={styles.actions}>
        <Button
          label="Activar notificaciones"
          onPress={() => {
            close();
            void activate();
          }}
          testID="push-prompt-activate"
        />
        <Button label="Ahora no" variant="ghost" onPress={close} testID="push-prompt-dismiss" />
      </View>
    </Card>
  );
}

export function PushPrompt() {
  const repo = useNotificationsRepository();
  const { account } = useAuth();
  if (!repo || !account || pushSupport() !== 'supported') return null;
  return <Prompt accountId={account.id} />;
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm },
  actions: { gap: spacing.xs },
});
