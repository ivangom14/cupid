import { Linking, StyleSheet, View } from 'react-native';

import { AppText, Button, Card, ErrorState, LoadingState } from '@/components';
import { spacing } from '@/design';
import { useAsync } from '@/features/auth/useAsync';
import { useAuth } from '@/session/authContext';

export const CONTACT_PENDING = 'Canal pendiente de configurar';

const CHANNELS = [
  { key: 'safetyEmail', label: 'Seguridad' },
  { key: 'privacyEmail', label: 'Privacidad' },
  { key: 'childSafetyEmail', label: 'Seguridad infantil' },
] as const;

const open = (url: string) => void Linking.openURL(url).catch(() => undefined);

/** «Contactar con cupii»: solo los canales que el servidor tiene configurados (nunca inventados). */
export function ContactBlock() {
  const { getContacts } = useAuth();
  const contacts = useAsync(getContacts);
  return (
    <Card style={styles.card} testID="contact-block">
      <AppText variant="title" accessibilityRole="header">
        Contactar con cupii
      </AppText>
      {contacts.loading ? (
        <LoadingState label="Cargando contactos…" />
      ) : contacts.error || !contacts.data ? (
        <ErrorState
          message={contacts.error ?? 'No hemos podido cargar los contactos.'}
          onRetry={() => void contacts.reload()}
        />
      ) : (
        <View style={styles.list}>
          {CHANNELS.map(({ key, label }) => {
            const email = contacts.data?.[key];
            return email ? (
              <Button
                key={key}
                label={`${label}: ${email}`}
                variant="ghost"
                accessibilityHint="Abre tu aplicación de correo"
                onPress={() => open(`mailto:${email}`)}
                testID={`contact-${key}`}
              />
            ) : (
              <AppText key={key} variant="caption" tone="muted" testID={`contact-${key}-pending`}>
                {label}: {CONTACT_PENDING}
              </AppText>
            );
          })}
          {contacts.data.supportUrl ? (
            <Button
              label="Ayuda y soporte"
              variant="ghost"
              onPress={() => open(contacts.data!.supportUrl!)}
              testID="contact-support"
            />
          ) : null}
        </View>
      )}
    </Card>
  );
}

const styles = StyleSheet.create({ card: { gap: spacing.sm }, list: { gap: spacing.xs } });
