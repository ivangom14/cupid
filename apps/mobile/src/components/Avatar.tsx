/** @deprecated Fase 1: usar `Portrait` (retrato ilustrado). Se conserva hasta que migren las pantallas. */
import { LinearGradient } from 'expo-linear-gradient';
import { StyleSheet, Text, View } from 'react-native';

import { colors } from '@/design';

interface Props {
  name: string;
  seed: number;
  /** 'hero' = large photo-like area; 'compact' = shorter hero for side-by-side cards; 'small' = round avatar. */
  variant?: 'hero' | 'compact' | 'small';
}

export function initialsOf(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w.charAt(0).toUpperCase())
    .join('');
}

export function gradientFor(seed: number): [string, string] {
  const h = Math.abs(Math.round(seed * 47)) % 360;
  return [`hsl(${h}, 70%, 48%)`, `hsl(${(h + 55) % 360}, 75%, 62%)`];
}

export function Avatar({ name, seed, variant = 'hero' }: Props) {
  const hero = variant !== 'small';
  const compact = variant === 'compact';
  const [a, b] = gradientFor(seed);
  const s = Math.abs(seed);
  return (
    <View
      accessible
      accessibilityRole="image"
      accessibilityLabel={`Imagen ficticia de ${name}`}
      style={hero ? [styles.hero, compact && styles.compact] : styles.small}
    >
      <LinearGradient
        colors={[a, b]}
        start={{ x: 0, y: 0 }}
        end={{ x: 1, y: 1 }}
        style={StyleSheet.absoluteFill}
      />
      <View
        style={[
          styles.shape,
          {
            width: hero ? 150 : 34,
            height: hero ? 150 : 34,
            borderRadius: 999,
            top: hero ? -40 + (s % 30) : -10,
            right: hero ? -30 + (s % 40) : -8,
            backgroundColor: 'rgba(255,255,255,0.18)',
          },
        ]}
      />
      <View
        style={[
          styles.shape,
          {
            width: hero ? 110 : 26,
            height: hero ? 110 : 26,
            borderRadius: hero ? 28 : 8,
            bottom: hero ? -30 : -8,
            left: hero ? 10 + (s % 60) : -6,
            backgroundColor: 'rgba(255,255,255,0.14)',
            transform: [{ rotate: `${(s * 13) % 60}deg` }],
          },
        ]}
      />
      <Text style={hero ? [styles.heroText, compact && styles.compactText] : styles.smallText}>
        {initialsOf(name)}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  hero: {
    height: 170,
    width: '100%',
    borderRadius: 16,
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
  },
  compact: { height: 120 },
  small: {
    width: 52,
    height: 52,
    borderRadius: 26,
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
  },
  shape: { position: 'absolute' },
  heroText: { fontSize: 56, fontWeight: '900', color: colors.onPrimary, letterSpacing: 2 },
  compactText: { fontSize: 38, letterSpacing: 1 },
  smallText: { fontSize: 18, fontWeight: '800', color: colors.onPrimary },
});
