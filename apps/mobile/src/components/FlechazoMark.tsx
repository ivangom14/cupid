import Svg, { G, Path } from 'react-native-svg';

import { colors } from '@/design';

/**
 * Trazados del símbolo de «¡Flechazo!» (viewBox 0 0 48 48). Exportados para que las animaciones
 * puedan mover cada pieza por separado (corazón, flecha y destello) sin duplicar la geometría.
 */
export const FLECHAZO_PATHS = {
  /** Corazón sólido y redondeado, centrado en (23, 26). */
  heart:
    'M23 37.76 C13.69 31.88 10.26 26.98 10.26 22.08 C10.26 18.06 13.3 15.02 17.02 15.02 C19.67 15.02 21.82 16.49 23 18.65 C24.18 16.49 26.33 15.02 28.98 15.02 C32.7 15.02 35.74 18.06 35.74 22.08 C35.74 26.98 32.31 31.88 23 37.76 Z',
  /** Astil en diagonal (cola abajo a la izquierda → punta arriba a la derecha); pasa tras el corazón. */
  shaft: 'M7.5 40.5 L38.96 9.04',
  /** Punta triangular: un único extremo con punta (nunca doble flecha). */
  head: 'M42.5 5.5 L39.74 14.76 L33.24 8.26 Z',
  /** Plumas en forma de hoja, inclinadas hacia atrás. El primer par basta a tamaño pequeño. */
  feathers: [
    'M10.33 37.67 Q6.47 36.03 3.78 38.48 Q6.98 40.2 10.33 37.67 Z',
    'M10.33 37.67 Q7.8 41.02 9.52 44.22 Q11.97 41.53 10.33 37.67 Z',
    'M13.3 34.7 Q9.44 33.06 6.75 35.51 Q9.95 37.23 13.3 34.7 Z',
    'M13.3 34.7 Q10.77 38.05 12.49 41.25 Q14.94 38.56 13.3 34.7 Z',
  ],
  /** Destello de cuatro puntas (química) en el hueco superior izquierdo. */
  spark: 'M10.5 5 Q11.1 9.4 15.5 10 Q11.1 10.6 10.5 15 Q9.9 10.6 5.5 10 Q9.9 9.4 10.5 5 Z',
} as const;

/** Por debajo de este tamaño se simplifica (un solo par de plumas) para que siga siendo legible. */
const SIMPLIFY_BELOW = 22;

export type FlechazoTone = 'onLight' | 'onAccent' | 'onNight';

/** Combinaciones de color probadas: corazón · flecha · destello. */
const TONES: Record<FlechazoTone, { heart: string; arrow: string; spark: string }> = {
  /** Sobre crema, blanco o violeta claro. */
  onLight: { heart: colors.accent, arrow: colors.night, spark: colors.primary },
  /** Sobre el coral del botón «¡Flechazo!». */
  onAccent: { heart: colors.onPrimary, arrow: colors.night, spark: colors.limeSoft },
  /** Sobre violeta noche o fotos oscurecidas. */
  onNight: { heart: colors.accent, arrow: colors.onNight, spark: colors.lime },
};

interface Props {
  size?: number;
  tone?: FlechazoTone;
  /** Sustituye el color de una pieza concreta. */
  heartColor?: string;
  arrowColor?: string;
  sparkColor?: string;
  /** Oculta el destello (p. ej. en contadores muy pequeños). */
  sparkle?: boolean;
  testID?: string;
}

/**
 * Símbolo de «¡Flechazo!» propio de cupii: corazón sólido atravesado por una flecha de Cupido
 * (punta y plumas reconocibles) con un pequeño destello. Formas redondeadas y rellenas para que
 * funcione igual a 96 px que a 16 px. Decorativo: el significado lo da el texto que lo acompaña.
 */
export function FlechazoMark({
  size = 28,
  tone = 'onLight',
  heartColor,
  arrowColor,
  sparkColor,
  sparkle = true,
  testID = 'flechazo-mark',
}: Props) {
  const palette = TONES[tone];
  const heart = heartColor ?? palette.heart;
  const arrow = arrowColor ?? palette.arrow;
  const spark = sparkColor ?? palette.spark;
  const feathers =
    size < SIMPLIFY_BELOW ? FLECHAZO_PATHS.feathers.slice(0, 2) : FLECHAZO_PATHS.feathers;
  return (
    <Svg width={size} height={size} viewBox="0 0 48 48" aria-hidden testID={testID}>
      <Path
        d={FLECHAZO_PATHS.shaft}
        stroke={arrow}
        strokeWidth={3.2}
        strokeLinecap="round"
        fill="none"
      />
      <G fill={arrow}>
        {feathers.map((d) => (
          <Path key={d} d={d} />
        ))}
      </G>
      <Path d={FLECHAZO_PATHS.heart} fill={heart} />
      <Path
        d={FLECHAZO_PATHS.head}
        fill={arrow}
        stroke={arrow}
        strokeWidth={2.2}
        strokeLinejoin="round"
      />
      {sparkle ? (
        <Path
          d={FLECHAZO_PATHS.spark}
          fill={spark}
          stroke={spark}
          strokeWidth={0.8}
          strokeLinejoin="round"
        />
      ) : null}
    </Svg>
  );
}
