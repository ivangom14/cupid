import { LinearGradient } from 'expo-linear-gradient';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';

import { colors, GALLERY_INDICATOR_HEIGHT, motion, radii, spacing } from '@/design';
import type { PublicProfile } from '@/domain';
import { useDuration } from '@/lib/motion';

import { mediaCount, prefetchPhoto, ProfilePhoto } from './ProfilePhoto';

interface Props {
  profile: PublicProfile;
  /** Foto visible (modo controlado). Sin él, la galería gestiona su propia posición. */
  index?: number;
  onIndexChange?: (index: number) => void;
  style?: StyleProp<ViewStyle>;
  radius?: number;
  /** Contenido sobre la foto (insignias, nombre…). Debe ser `pointerEvents="none"` salvo que sea pulsable. */
  overlay?: ReactNode;
  /** Separación extra sobre los indicadores (p. ej. zona segura superior). */
  topInset?: number;
  testID?: string;
}

/**
 * Galería de fotos de un perfil. Navegación por zonas táctiles (tercio izquierdo = anterior, derecho =
 * siguiente), nunca por swipe horizontal: en «Para ti» ese gesto decide. Con una sola imagen no hay
 * indicadores ni zonas. Sin fotos reales muestra los retratos ilustrados (vía `ProfilePhoto`).
 */
export function PhotoGallery({
  profile,
  index,
  onIndexChange,
  style,
  radius = 0,
  overlay,
  topInset = 0,
  testID,
}: Props) {
  const count = mediaCount(profile);
  const [inner, setInner] = useState(0);
  const current = Math.max(0, Math.min(count - 1, index ?? inner));

  const duration = useDuration(motion.gallery);
  const fade = useSharedValue(1);
  // Fundido cruzado: la foto anterior queda debajo, fija, hasta que la nueva termina de aparecer
  // (nunca se ve un fondo vacío ni un destello).
  const [previous, setPrevious] = useState<number | null>(null);
  const last = useRef(current);
  useEffect(() => {
    if (last.current === current) return;
    const old = last.current;
    last.current = current;
    setPrevious(old);
    fade.set(0);
    fade.set(withTiming(1, { duration }));
    const timer = setTimeout(() => setPrevious(null), duration + 60);
    return () => clearTimeout(timer);
  }, [current, duration, fade]);
  const fadeStyle = useAnimatedStyle(() => ({ opacity: fade.get() }));

  // Solo se monta la foto visible (y la anterior durante el fundido); se precarga la siguiente.
  useEffect(() => {
    prefetchPhoto(profile.photos[current + 1]);
  }, [profile.photos, current]);

  const go = (next: number) => {
    const clamped = Math.max(0, Math.min(count - 1, next));
    if (clamped === current) return;
    if (index === undefined) setInner(clamped);
    onIndexChange?.(clamped);
  };

  const multiple = count > 1;
  const shaded = multiple || overlay != null;
  return (
    <View
      style={[styles.box, { borderRadius: radius }, style]}
      testID={testID}
      accessibilityLabel={`Fotos de ${profile.displayName}`}
    >
      {previous !== null && previous !== current ? (
        <View style={StyleSheet.absoluteFill} pointerEvents="none">
          <ProfilePhoto profile={profile} index={previous} style={StyleSheet.absoluteFill} />
        </View>
      ) : null}
      <Animated.View style={[StyleSheet.absoluteFill, fadeStyle]}>
        <ProfilePhoto profile={profile} index={current} style={StyleSheet.absoluteFill} />
      </Animated.View>
      {shaded ? (
        <LinearGradient
          colors={[colors.scrimTopStrong, colors.scrimTop]}
          style={styles.scrimTop}
          pointerEvents="none"
        />
      ) : null}
      {overlay != null ? (
        <LinearGradient
          colors={[colors.scrimTop, colors.scrimBottom, colors.scrimBottom]}
          locations={[0, 0.8, 1]}
          style={styles.scrimBottom}
          pointerEvents="none"
        />
      ) : null}
      {multiple ? (
        <View style={styles.zones} pointerEvents="box-none">
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Foto anterior"
            accessibilityState={{ disabled: current === 0 }}
            disabled={current === 0}
            onPress={() => go(current - 1)}
            style={styles.zoneSide}
            testID="gallery-prev"
          />
          <View style={styles.zoneMid} pointerEvents="none" />
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Foto siguiente"
            accessibilityState={{ disabled: current === count - 1 }}
            disabled={current === count - 1}
            onPress={() => go(current + 1)}
            style={styles.zoneSide}
            testID="gallery-next"
          />
        </View>
      ) : null}
      {overlay != null ? (
        <View style={styles.overlay} pointerEvents="box-none">
          {overlay}
        </View>
      ) : null}
      {multiple ? (
        <View
          style={[styles.bars, { top: spacing.sm + topInset }]}
          accessible
          accessibilityLabel={`Foto ${current + 1} de ${count}`}
          accessibilityLiveRegion="polite"
          pointerEvents="none"
          testID="gallery-indicators"
        >
          {Array.from({ length: count }, (_, i) => (
            <View
              key={i}
              style={[styles.bar, i === current && styles.barActive]}
              testID={i === current ? 'gallery-bar-active' : 'gallery-bar'}
            />
          ))}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { overflow: 'hidden', backgroundColor: colors.backgroundAlt },
  scrimTop: { position: 'absolute', left: 0, right: 0, top: 0, height: '24%' },
  scrimBottom: { position: 'absolute', left: 0, right: 0, bottom: 0, height: '60%' },
  zones: { ...StyleSheet.absoluteFill, flexDirection: 'row' },
  zoneSide: { flex: 1 },
  zoneMid: { flex: 1 },
  overlay: StyleSheet.absoluteFill,
  bars: {
    position: 'absolute',
    left: spacing.md,
    right: spacing.md,
    flexDirection: 'row',
    gap: spacing.xs,
  },
  bar: {
    flex: 1,
    height: GALLERY_INDICATOR_HEIGHT,
    borderRadius: radii.pill,
    backgroundColor: colors.galleryDot,
  },
  barActive: { backgroundColor: colors.galleryDotActive },
});
