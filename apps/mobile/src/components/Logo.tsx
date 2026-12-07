import { View } from 'react-native';
import Svg, { Circle, G, Path } from 'react-native-svg';

import { colors } from '@/design';

import { arrowArc } from './arrowArc';

interface Props {
  variant?: 'wordmark' | 'mark';
  /** Ancho en px del wordmark; lado en px de la marca. */
  size?: number;
  tone?: 'brand' | 'light';
}

const TONES = {
  brand: { main: colors.primary, spark: colors.accent },
  light: { main: colors.onNight, spark: colors.lime },
} as const;

const STROKE = 9;

/**
 * cupii. Las dos «i» son dos personas (cabeza + cuerpo) unidas por el arco de una flecha de cupido.
 * Letras dibujadas como trazos geométricos (sin depender de la fuente cargada).
 */
export function Logo({ variant = 'wordmark', size, tone = 'brand' }: Props) {
  const t = TONES[tone];
  if (variant === 'mark') {
    const s = size ?? 44;
    const a = arrowArc(20, 20, 44, 17, 24, 6);
    return (
      <View accessible accessibilityRole="image" accessibilityLabel="cupii" testID="logo-mark">
        <Svg width={s} height={s} viewBox="0 0 64 64">
          <G stroke={t.main} strokeWidth={STROKE} strokeLinecap="round" fill="none">
            <Path d="M20 42 V56" />
            <Path d="M44 42 V56" stroke={t.main} />
          </G>
          <Circle cx={20} cy={28} r={7.5} fill={t.main} />
          <Circle cx={44} cy={28} r={7.5} fill={t.spark} />
          <G
            stroke={t.spark}
            strokeWidth={4}
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          >
            <Path d={a.arc} />
            <Path d={a.head} />
          </G>
        </Svg>
      </View>
    );
  }
  const w = size ?? 132;
  const a = arrowArc(154, 7, 174, 4, 26, 6);
  return (
    <View accessible accessibilityRole="image" accessibilityLabel="cupii" testID="logo-wordmark">
      <Svg width={w} height={(w * 96) / 184} viewBox="0 -16 184 96">
        <G
          stroke={t.main}
          strokeWidth={STROKE}
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        >
          <Path d="M36.3 33.7 A16 16 0 1 0 36.3 54.3" />
          <Path d="M60 28 V48 A12 12 0 0 0 84 48 M84 28 V60" />
          <Path d="M104 28 V76" />
          <Circle cx={120} cy={44} r={16} />
          <Path d="M154 28 V60" />
          <Path d="M174 28 V60" />
        </G>
        <Circle cx={154} cy={14} r={6.5} fill={t.main} />
        <Circle cx={174} cy={14} r={6.5} fill={t.spark} />
        <G
          stroke={t.spark}
          strokeWidth={4}
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        >
          <Path d={a.arc} />
          <Path d={a.head} />
        </G>
      </Svg>
    </View>
  );
}
