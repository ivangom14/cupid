// Piezas visuales compartidas de la reputación: sobrias, sin fotos de otros Cupidos ni cifras de
// puntuación. Todo color, tamaño y espaciado sale de los tokens.
import type { ReactNode } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText, Card, Icon, type IconName } from '@/components';
import { pressFeedback } from '@/components/interaction';
import { colors, levelColors, MIN_TOUCH, radii, spacing, strokes } from '@/design';
import {
  initialOf,
  type LevelId,
  type BadgeView,
  type LevelRequirement,
  REQUIREMENT_LABEL,
  requirementDetail,
} from '@/domain/reputation';
import { useFocusVisible } from '@/platform';

const BADGE_ICONS: readonly IconName[] = [
  'link',
  'people',
  'ribbon',
  'eye',
  'locate',
  'chatbubbles',
  'thumbs-up',
  'diamond',
  'calendar',
  'shield-checkmark',
  'trending-up',
];

/** Icono del catálogo del servidor; uno desconocido usa el genérico. */
export function badgeIcon(icon: string): IconName {
  return BADGE_ICONS.find((i) => i === icon) ?? 'sparkles-outline';
}

/** Inicial del nombre de pila: nunca fotos de otros Cupidos. Decorativo (el nombre va al lado). */
export function Monogram({
  name,
  size = 'md',
  level,
}: {
  name: string;
  size?: 'md' | 'lg';
  /** Con nivel, el anillo del monograma lleva el color del nivel (R3). */
  level?: LevelId;
}) {
  const ring = level ? { borderWidth: strokes.bold, borderColor: levelColors[level].ring } : null;
  return (
    <View style={[styles.mono, size === 'lg' && styles.monoLg, ring]} aria-hidden>
      <AppText variant={size === 'lg' ? 'h1' : 'title'} tone="primary">
        {initialOf(name)}
      </AppText>
    </View>
  );
}

/**
 * Tarjeta-enlace de «Logros»: título, acción «Ver» y contenido. Toda la tarjeta es el botón (un
 * solo destino), con el anillo de foco solo para teclado.
 */
export function LinkCard({
  title,
  aside,
  action = 'Ver',
  label,
  onPress,
  children,
  testID,
}: {
  title: string;
  aside?: string;
  action?: string;
  /** Etiqueta accesible completa (resume el contenido). */
  label: string;
  onPress: () => void;
  children: ReactNode;
  testID?: string;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      testID={testID}
      {...focusProps}
      style={(state) => [styles.pressable, pressFeedback(state, undefined, focusVisible)]}
    >
      <Card style={styles.linkCard}>
        <View style={styles.linkHead}>
          <AppText variant="h2" style={styles.flex}>
            {title}
          </AppText>
          {aside ? (
            <AppText variant="caption" tone="muted">
              {aside}
            </AppText>
          ) : null}
          <View style={styles.linkAction}>
            <AppText variant="label" tone="primary">
              {action}
            </AppText>
            <Icon name="chevron-forward" size={18} color={colors.primaryInk} />
          </View>
        </View>
        {children}
      </Card>
    </Pressable>
  );
}

/** Barra de avance hacia el siguiente nivel, sin números visibles. */
export function ProgressBar({
  fraction,
  label,
  valueText,
}: {
  fraction: number;
  label: string;
  valueText?: string;
}) {
  const value = Math.round(Math.min(1, Math.max(0, fraction)) * 100);
  return (
    <View
      style={styles.track}
      accessible
      accessibilityRole="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={value}
      aria-valuetext={valueText}
    >
      <View style={[styles.fill, { width: `${value}%` }]} />
    </View>
  );
}

export function RequirementRow({ requirement }: { requirement: LevelRequirement }) {
  const detail = requirementDetail(requirement);
  const label = REQUIREMENT_LABEL[requirement.id];
  return (
    <View
      style={styles.requirement}
      accessible
      accessibilityLabel={`${label}: ${detail}. ${requirement.met ? 'Cumplido' : 'Pendiente'}`}
      testID={`requirement-${requirement.id}`}
    >
      <Icon
        name={requirement.met ? 'checkmark-circle' : 'hourglass-outline'}
        size={20}
        color={requirement.met ? colors.success : colors.inkSubtle}
      />
      <AppText style={styles.flex}>{label}</AppText>
      <AppText variant="caption" tone="muted">
        {detail}
      </AppText>
    </View>
  );
}

/** Insignia pequeña (icono + nombre); el nombre viene del catálogo del servidor. */
export function BadgeTag({ badge }: { badge: Pick<BadgeView, 'name' | 'icon'> }) {
  return (
    <View style={styles.tag}>
      <Icon name={badgeIcon(badge.icon)} size={14} color={colors.onLime} />
      <AppText variant="caption">{badge.name}</AppText>
    </View>
  );
}

export function BadgeTags({ ids, catalog }: { ids: string[]; catalog: BadgeView[] | undefined }) {
  const badges = ids.flatMap((id) => catalog?.find((b) => b.id === id) ?? []);
  if (badges.length === 0) return null;
  return (
    <View style={styles.tags}>
      {badges.map((b) => (
        <BadgeTag key={b.id} badge={b} />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  pressable: { minHeight: MIN_TOUCH },
  linkCard: { gap: spacing.md },
  linkHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  linkAction: { flexDirection: 'row', alignItems: 'center', gap: spacing.xxs },
  mono: {
    width: spacing.huge,
    height: spacing.huge,
    borderRadius: radii.pill,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  monoLg: { width: spacing.huge * 2, height: spacing.huge * 2 },
  track: {
    height: spacing.sm,
    borderRadius: radii.pill,
    backgroundColor: colors.primarySoft,
    overflow: 'hidden',
  },
  fill: { height: '100%', borderRadius: radii.pill, backgroundColor: colors.primary },
  requirement: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  tag: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    backgroundColor: colors.limeSoft,
    borderRadius: radii.pill,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
  },
});
