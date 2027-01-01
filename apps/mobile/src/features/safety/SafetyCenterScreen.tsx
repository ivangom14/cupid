import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Card } from '@/components';
import { spacing } from '@/design';

import { ContactBlock, PublicLinks } from '@/features/legal';

import { useSafetyStatus } from './hooks';
import { SafetyPage } from './SafetyPage';

export const EMERGENCY_TEXT = 'Si tú o alguien está en peligro inmediato, llama al 112.';

/** Centro de seguridad (`/safety`): bloqueados, normas y ayuda, mis denuncias y mis medidas. */
export function SafetyCenterScreen() {
  const router = useRouter();
  const status = useSafetyStatus();
  const limited = (status.data?.restricted.length ?? 0) > 0;
  return (
    <SafetyPage title="Centro de seguridad" fallback="/profile" testID="safety-center-screen">
      <Card style={styles.emergency} testID="safety-emergency">
        <AppText variant="bodyStrong">{EMERGENCY_TEXT}</AppText>
        <AppText variant="caption" tone="muted">
          cupii no puede garantizar tu seguridad. Usa estas herramientas y tu propio criterio.
        </AppText>
      </Card>
      {limited ? (
        <Card style={styles.emergency} testID="safety-limited" accessibilityRole="alert">
          <AppText variant="bodyStrong">Algunas funciones están limitadas en tu cuenta</AppText>
          <AppText variant="caption" tone="muted">
            Consulta «Mis medidas» para saber más y, si lo ves injusto, apelar.
          </AppText>
        </Card>
      ) : null}
      <View style={styles.list}>
        <Button
          label="Personas bloqueadas"
          variant="secondary"
          icon="hand-left-outline"
          onPress={() => router.push('/safety/blocked')}
          testID="open-blocked"
        />
        <Button
          label="Normas, consejos y ayuda"
          variant="secondary"
          icon="help-circle-outline"
          onPress={() => router.push('/safety/guide')}
          testID="open-guide"
        />
        <Button
          label="Mis denuncias"
          variant="secondary"
          icon="flag-outline"
          onPress={() => router.push('/safety/reports')}
          testID="open-reports"
        />
        <Button
          label="Mis medidas y apelaciones"
          variant="secondary"
          icon="shield-checkmark-outline"
          onPress={() => router.push('/safety/measures')}
          testID="open-measures"
        />
      </View>
      <ContactBlock />
      <PublicLinks />
    </SafetyPage>
  );
}

const styles = StyleSheet.create({ emergency: { gap: spacing.xs }, list: { gap: spacing.md } });
