import { Linking, StyleSheet, View } from 'react-native';

import { AppText, Button, Card, ErrorState, LoadingState } from '@/components';
import { spacing } from '@/design';

import { EMERGENCY_TEXT } from './SafetyCenterScreen';
import { useSafetyCenter } from './hooks';
import { SafetyPage } from './SafetyPage';

/** Normas de la comunidad, consejos y vías de ayuda (`/safety/guide`), del servidor (versionado). */
export function CommunityGuideScreen() {
  const query = useSafetyCenter();
  const center = query.data;
  let body;
  if (query.isPending) body = <LoadingState label="Cargando…" />;
  else if (query.isError || !center) {
    body = (
      <ErrorState message="No hemos podido cargar la guía." onRetry={() => void query.refetch()} />
    );
  } else {
    body = (
      <View style={styles.root} testID="guide-content">
        {center.draft ? (
          <Card style={styles.card} testID="guide-draft">
            <AppText variant="caption" tone="muted">
              Borrador · {center.draftNotice}
            </AppText>
          </Card>
        ) : null}
        <Card style={styles.card} testID="guide-emergency">
          <AppText variant="bodyStrong">{center.emergencyNotice || EMERGENCY_TEXT}</AppText>
          <AppText variant="caption" tone="muted">
            cupii no puede garantizar tu seguridad: cuida tus datos y confía en tu intuición.
          </AppText>
        </Card>
        <Section title="Normas de la comunidad">
          {center.norms.map((n) => (
            <Entry key={n.id} title={n.title} body={n.body} />
          ))}
        </Section>
        <Section title="Consejos de seguridad">
          {center.tips.map((n) => (
            <Entry key={n.id} title={n.title} body={n.body} />
          ))}
        </Section>
        <Section title="Dónde pedir ayuda">
          {center.helpLines.map((h) => (
            <View key={h.id} style={styles.entry}>
              <Entry title={h.title} body={h.body} />
              {h.phone ? (
                <Button
                  label={`Llamar al ${h.phone}`}
                  variant={h.emergency ? 'secondary' : 'soft'}
                  icon="link-outline"
                  onPress={() => void Linking.openURL(`tel:${h.phone}`)}
                  testID={`call-${h.id}`}
                />
              ) : null}
            </View>
          ))}
        </Section>
      </View>
    );
  }
  return (
    <SafetyPage title="Normas, consejos y ayuda" testID="guide-screen">
      {body}
    </SafetyPage>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <View style={styles.section}>
      <AppText variant="h2" accessibilityRole="header">
        {title}
      </AppText>
      {children}
    </View>
  );
}

function Entry({ title, body }: { title: string; body: string }) {
  return (
    <View style={styles.entryText}>
      <AppText variant="bodyStrong">{title}</AppText>
      <AppText tone="muted">{body}</AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { gap: spacing.xl },
  card: { gap: spacing.xs },
  section: { gap: spacing.md },
  entry: { gap: spacing.sm },
  entryText: { gap: spacing.xxs },
});
