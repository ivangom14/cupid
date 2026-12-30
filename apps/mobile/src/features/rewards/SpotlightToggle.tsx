import { StyleSheet, View } from 'react-native';

import { AppText, ToggleRow } from '@/components';
import { spacing } from '@/design';
import { SECTION_TITLE, SPOTLIGHT_MISSING_LABEL, type SpotlightStatus } from '@/domain/rewards';

import { useSpotlightParticipation } from './hooks';

function note(s: SpotlightStatus): string | null {
  if (s.featuredNow) return `Ahora apareces en «${SECTION_TITLE[s.featuredNow]}», en Descubrir.`;
  if (!s.participating) return null;
  if (s.missing.length > 0) {
    return `Aún no puedes aparecer. Falta: ${s.missing.map((m) => SPOTLIGHT_MISSING_LABEL[m]).join('; ')}.`;
  }
  return 'Aparecerás cuando te llegue el turno.';
}

/** Consentimiento voluntario para «Descubrir Cupidos», distinto del de la clasificación. */
export function SpotlightToggle({ status }: { status: SpotlightStatus }) {
  const participation = useSpotlightParticipation();
  const text = note(status);
  return (
    <View style={styles.box} testID="spotlight-settings">
      <AppText variant="title" accessibilityRole="header">
        Descubrir Cupidos
      </AppText>
      <ToggleRow
        icon="people"
        title="Aparecer en Descubrir Cupidos"
        description="Voluntario. Puedes salir cuando quieras."
        value={status.participating}
        disabled={participation.isPending}
        onValueChange={(value) => participation.mutate(value)}
        testID="toggle-spotlight"
      />
      <AppText variant="caption" tone="muted">
        Se muestran tu nombre de pila, tu nivel, tus insignias y tus marcas; nunca fotos ni cifras.
        Solo apareces si tienes una recompensa de visibilidad activa, y por turnos con otros
        Cupidos.
      </AppText>
      {text ? (
        <AppText testID="spotlight-note" accessibilityLiveRegion="polite">
          {text}
        </AppText>
      ) : null}
      {participation.isError ? (
        <AppText tone="accent" accessibilityRole="alert" testID="spotlight-error">
          No se ha podido guardar el cambio. Inténtalo de nuevo.
        </AppText>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({ box: { gap: spacing.md } });
