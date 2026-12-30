// Piezas visuales de las recompensas: sobrias, sin colores ni tamaños literales.
import { StyleSheet, View } from 'react-native';

import { AppText, Chip, Icon, type IconName } from '@/components';
import { colors, radii, spacing } from '@/design';
import { Monogram } from '@/features/reputation/parts';
import type { LevelId } from '@/domain/reputation';
import { MARK_LABEL, type Benefit } from '@/domain/rewards';

const ICONS: readonly IconName[] = [
  'sparkles',
  'shield-checkmark',
  'star',
  'trending-up',
  'ribbon',
];

/** Icono del catálogo del servidor; uno desconocido usa el genérico. */
export function rewardIcon(icon: string): IconName {
  return ICONS.find((i) => i === icon) ?? 'sparkles-outline';
}

/** Icono dentro de un círculo lavanda (decorativo: el nombre va al lado). */
export function RewardIcon({ icon, muted }: { icon: string; muted?: boolean }) {
  return (
    <View style={styles.circle} aria-hidden>
      <Icon
        name={rewardIcon(icon)}
        size={20}
        color={muted ? colors.inkSubtle : colors.primaryInk}
      />
    </View>
  );
}

/** Monograma con el «Marco de nivel» si lo tiene (y el color de su nivel, si se conoce). */
export function MarkedMonogram({
  name,
  marks,
  size,
  level,
}: {
  name: string;
  marks: readonly Benefit[];
  size?: 'md' | 'lg';
  level?: LevelId;
}) {
  const framed = marks.includes('public_frame');
  return (
    <View style={[styles.frame, framed && styles.framed]} testID={framed ? 'frame' : undefined}>
      <Monogram name={name} size={size} level={level} />
    </View>
  );
}

/** Marcas de reconocimiento en texto (el marco se dice también para lectores de pantalla). */
export function MarkChips({ marks }: { marks: readonly Benefit[] }) {
  const shown = marks.filter(
    (m): m is keyof typeof MARK_LABEL => m === 'public_seal' || m === 'public_ribbon',
  );
  if (shown.length === 0) return null;
  return (
    <View style={styles.chips}>
      {shown.map((m) => (
        <Chip key={m} label={MARK_LABEL[m]} size="sm" tone="lime" />
      ))}
    </View>
  );
}

/** Condición en palabras con ✓ o pendiente. */
export function ConditionRow({ label, met }: { label: string; met: boolean }) {
  return (
    <View
      style={styles.row}
      accessible
      accessibilityLabel={`${label}. ${met ? 'Cumplido' : 'Pendiente'}`}
    >
      <Icon
        name={met ? 'checkmark-circle' : 'hourglass-outline'}
        size={20}
        color={met ? colors.success : colors.inkSubtle}
      />
      <AppText style={styles.flex}>{label}</AppText>
      <AppText variant="caption" tone="muted">
        {met ? 'Cumplido' : 'Pendiente'}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  circle: {
    width: spacing.huge,
    height: spacing.huge,
    borderRadius: radii.pill,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  frame: {
    padding: spacing.xxs,
    borderRadius: radii.pill,
    borderWidth: 2,
    borderColor: 'transparent',
  },
  framed: { borderColor: colors.primary },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  row: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
});
