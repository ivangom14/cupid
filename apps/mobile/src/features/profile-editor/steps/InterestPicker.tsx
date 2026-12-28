import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Icon, type IconName } from '@/components';
import { pressFeedback, type PressState } from '@/components/interaction';
import { colors, MIN_TOUCH, radii, spacing, strokes } from '@/design';
import { PROFILE_CATALOG, PROFILE_LIMITS as L, type InterestId } from '@/domain/profile';
import { useFocusVisible } from '@/platform';

const ICONS: Record<InterestId, IconName> = {
  sport: 'sport-outline',
  music: 'music-outline',
  travel: 'travel-outline',
  food: 'food-outline',
  film_series: 'film-outline',
  nature: 'leaf-outline',
  technology: 'technology-outline',
  art_culture: 'art-outline',
  reading: 'book-outline',
  plans: 'plans-outline',
};

const ICON_SIZE = 22;
const CHECK_SIZE = 12;

interface Props {
  selected: readonly InterestId[];
  onChange: (selected: InterestId[]) => void;
}

/**
 * Los intereses del catálogo a la vista, sin categorías ni desplegables. Con el máximo elegido, el
 * resto queda desactivado hasta que se quite alguno.
 */
export function InterestPicker({ selected, onChange }: Props) {
  const full = selected.length >= L.interestsMax;
  return (
    <View style={styles.wrap}>
      <View style={styles.grid} testID="interest-grid">
        {PROFILE_CATALOG.interests.map(({ id, label }) => {
          const on = selected.includes(id);
          return (
            <Tile
              key={id}
              id={id}
              label={label}
              selected={on}
              disabled={full && !on}
              onPress={() => {
                if (on) onChange(selected.filter((x) => x !== id));
                else if (!full) onChange([...selected, id]);
              }}
            />
          );
        })}
      </View>
      <View accessibilityLiveRegion="polite" aria-live="polite">
        {full ? (
          <AppText variant="caption" tone="onAccentSoft" testID="interests-limit">
            {`Ya tienes ${L.interestsMax}. Quita alguno para elegir otro.`}
          </AppText>
        ) : null}
      </View>
    </View>
  );
}

function Tile({
  id,
  label,
  selected,
  disabled,
  onPress,
}: {
  id: InterestId;
  label: string;
  selected: boolean;
  disabled: boolean;
  onPress: () => void;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  const color = selected ? colors.onPrimary : colors.ink;
  return (
    <Pressable
      accessibilityRole="checkbox"
      accessibilityLabel={label}
      aria-checked={selected}
      aria-disabled={disabled}
      disabled={disabled}
      onPress={onPress}
      testID={`interest-${id}`}
      {...focusProps}
      style={(state: PressState) => [
        styles.tile,
        selected && styles.tileOn,
        disabled && styles.tileOff,
        pressFeedback(state, 0.97, focusVisible),
      ]}
    >
      <View style={styles.icon}>
        <Icon name={ICONS[id]} size={ICON_SIZE} color={color} />
      </View>
      <AppText variant="label" style={[styles.label, { color }]}>
        {label}
      </AppText>
      {/* Marca en la esquina (no solo color), sin quitar ancho a la etiqueta. */}
      {selected ? (
        <View style={styles.check}>
          <Icon name="checkmark" size={CHECK_SIZE} color={colors.onLime} />
        </View>
      ) : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  tile: {
    // Dos columnas en móvil: cada ficha crece hasta llenar su media fila.
    flexBasis: '45%',
    flexGrow: 1,
    minHeight: MIN_TOUCH + spacing.sm,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.sm,
    borderRadius: radii.lg,
    borderWidth: strokes.bold,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  tileOn: { backgroundColor: colors.primary, borderColor: colors.stroke },
  tileOff: { opacity: 0.45 },
  icon: { flexShrink: 0 },
  label: { flex: 1 },
  check: {
    position: 'absolute',
    top: -spacing.xs,
    right: -spacing.xxs,
    padding: spacing.xxs,
    borderRadius: radii.pill,
    borderWidth: strokes.hair,
    borderColor: colors.stroke,
    backgroundColor: colors.lime,
  },
});
