import Svg, { Circle, Path } from 'react-native-svg';

import { colors } from '@/design';

import { GLYPHS, type Glyph } from './iconPaths';

/**
 * Nombres de icono (se conservan los de la etapa con Ionicons para no tocar las pantallas). Los
 * glifos son propios (`iconPaths.ts`, rediseño Verbena). Añadir allí antes de usar un icono nuevo.
 */
export type IconName = keyof typeof GLYPHS;

interface Props {
  name: IconName;
  size?: number;
  color?: string;
}

const STROKE = 1.9;

/** Icono decorativo (oculto a lectores de pantalla: el control que lo lleva tiene su etiqueta). */
export function Icon({ name, size = 22, color = colors.ink }: Props) {
  const glyph: Glyph = GLYPHS[name];
  // Variante sólida: los nombres sin «-outline» rellenan los trazados marcados.
  const solid = !name.endsWith('-outline');
  const filled = new Set(solid ? (glyph.fill ?? []) : []);
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" aria-hidden testID={`icon-${name}`}>
      {glyph.paths.map((d, i) => (
        <Path
          key={i}
          d={d}
          stroke={color}
          strokeWidth={STROKE}
          strokeLinecap="round"
          strokeLinejoin="round"
          fill={filled.has(i) ? color : 'none'}
        />
      ))}
      {glyph.dots?.map(([cx, cy, r], i) => (
        <Circle key={`d${i}`} cx={cx} cy={cy} r={r} fill={color} />
      ))}
    </Svg>
  );
}
