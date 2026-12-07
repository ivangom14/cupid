import Svg, { G, Path } from 'react-native-svg';

import { colors } from '@/design';

interface Props {
  size?: number;
  /** Color del corazón. */
  color?: string;
  /** Color de la flecha (por defecto, el coral de la marca). */
  accentColor?: string;
}

/** Corazón de dos curvas desiguales (como las dos «i» del logo, una algo más alta que la otra). */
const HEART =
  'M16 27 C6 20.5 3.5 14.5 6.5 10.5 C9.2 7 14.4 8 16 12.6 C18 8 23.6 7 26 11 C28.4 15 25 21 16 27 Z';
/** Flecha de Cupido en diagonal, con punta y plumas en ángulo recto. */
const SHAFT = 'M5 27 L27 5';
const HEAD = 'M20 5 L27 5 L27 12';
const FLETCH = 'M5 20 L5 27 L12 27';

/**
 * Símbolo de «¡Flechazo!»: un corazón geométrico atravesado por una flecha de Cupido.
 * Trazos redondeados, como el logotipo. Decorativo: el significado lo da el texto que lo acompaña.
 */
export function FlechazoMark({
  size = 28,
  color = colors.ink,
  accentColor = colors.accent,
}: Props) {
  return (
    <Svg width={size} height={size} viewBox="0 0 32 32" aria-hidden testID="flechazo-mark">
      <G stroke={color} strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" fill="none">
        <Path d={HEART} />
      </G>
      <G
        stroke={accentColor}
        strokeWidth={2.8}
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      >
        <Path d={SHAFT} />
        <Path d={HEAD} />
        <Path d={FLETCH} />
      </G>
    </Svg>
  );
}
