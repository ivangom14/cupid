import { useRouter } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText, Button, Sheet, ToggleRow } from '@/components';
import { spacing } from '@/design';
import {
  LEVELS,
  RANKING_MIN_LEVEL,
  RANKING_MIN_RESULTS,
  type MyReputation,
} from '@/domain/reputation';
import type { SpotlightStatus } from '@/domain/rewards';
import { SpotlightToggle } from '@/features/rewards/SpotlightToggle';

import { useRankingParticipation } from './hooks';

/**
 * Ajustes de «Logros» (⋯): la participación voluntaria en la clasificación y en «Descubrir
 * Cupidos», y el historial de recompensas. Fuera de la pantalla principal, que solo informa.
 */
export function LogrosSettingsSheet({
  visible,
  onClose,
  reputation,
  spotlight,
}: {
  visible: boolean;
  onClose: () => void;
  reputation: MyReputation;
  /** Estado de «Descubrir Cupidos» (de las recompensas); sin él, no se ofrece el interruptor. */
  spotlight?: SpotlightStatus;
}) {
  const router = useRouter();
  const participation = useRankingParticipation();
  return (
    <Sheet visible={visible} title="Ajustes de Logros" onClose={onClose} testID="logros-settings">
      <View style={styles.section}>
        <AppText variant="title" accessibilityRole="header">
          Clasificación
        </AppText>
        <ToggleRow
          icon="people"
          title="Aparecer en la clasificación"
          description="Voluntario. Puedes salir cuando quieras."
          value={reputation.ranking.participating}
          disabled={participation.isPending}
          onValueChange={(value) => participation.mutate(value)}
          testID="toggle-ranking"
        />
        <AppText variant="caption" tone="muted">
          Si participas, otros Cupidos verán tu nombre de pila, tu nivel y tus insignias. Nunca
          fotos ni cifras.
        </AppText>
        {participation.isError ? (
          <AppText tone="accent" accessibilityRole="alert" testID="participation-error">
            No se ha podido guardar el cambio. Inténtalo de nuevo.
          </AppText>
        ) : null}
      </View>
      {spotlight ? <SpotlightToggle status={spotlight} /> : null}
      <Button
        label="Historial de recompensas"
        variant="secondary"
        icon="calendar"
        onPress={() => {
          onClose();
          router.push('/rewards/history');
        }}
        testID="open-reward-history"
      />
    </Sheet>
  );
}

/** «¿Cómo se gana reputación?»: lo que cuenta, lo que no y los seis niveles. */
export function HowItWorksSheet({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  return (
    <Sheet
      visible={visible}
      title="Cómo se gana reputación"
      onClose={onClose}
      testID="how-it-works"
      footer={<Button label="Entendido" onPress={onClose} testID="how-it-works-done" />}
    >
      <AppText variant="bodyStrong">Importa más acertar que recomendar mucho.</AppText>
      <AppText tone="muted">
        Cuentan los resultados de tus recomendaciones: aceptación mutua, constancia y conexiones que
        van a más. No cuentan los votos ni los mensajes, y «No encajan» nunca te resta.
      </AppText>
      <AppText tone="muted">
        Nunca se muestra quién dijo que no ni datos de parejas concretas.
      </AppText>
      <AppText tone="muted">
        La clasificación es voluntaria y se abre en el nivel {RANKING_MIN_LEVEL} (
        {LEVELS[RANKING_MIN_LEVEL].name}) con al menos {RANKING_MIN_RESULTS} recomendaciones con
        resultado.
      </AppText>
      <View style={styles.levels}>
        {([1, 2, 3, 4, 5, 6] as const).map((l) => (
          <View key={l} style={styles.level}>
            <AppText variant="bodyStrong">
              {l}. {LEVELS[l].name}
            </AppText>
            <AppText variant="caption" tone="muted">
              {LEVELS[l].description}
            </AppText>
          </View>
        ))}
      </View>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.sm },
  levels: { gap: spacing.md },
  level: { gap: spacing.xxs },
});
