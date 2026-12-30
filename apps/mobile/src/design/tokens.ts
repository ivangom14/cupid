/**
 * cupii design tokens — ÚNICA fuente de colores, tipografía, espaciado, radios, sombras y movimiento.
 * Las pantallas no deben declarar valores literales: usan estos tokens o los componentes de `@/components`.
 * Guía: docs/DESIGN_SYSTEM.md
 */
import { Platform, type TextStyle, type ViewStyle } from 'react-native';

/**
 * Paleta base · dirección «Verbena» (rediseño R1/R2, elegida por el propietario el 2026-12-27):
 * mandarina como marca y «¡Flechazo!», ciruela para texto, bordes y momentos noche, lienzo lavanda,
 * lila para comunidad y chispas, limón solo para pegatinas de logro. Los tonos violeta/coral/crema
 * anteriores se conservan solo para los retratos ilustrados.
 */
export const palette = {
  // Verbena
  mandarin500: '#FF5A2C',
  mandarin600: '#E8471B',
  mandarin800: '#A8320C',
  mandarin100: '#FFE1D4',
  mandarin200: '#FFC7B0',
  mandarin900: '#8E2A0B',
  plum900: '#25113A',
  plum800: '#3A2353',
  /** Pista del anillo de nivel sobre el bloque noche (R3). */
  plum700: '#4B2F68',
  lavender50: '#F9F7FD',
  lavender100: '#F3F0FA',
  lavender200: '#E7E1F6',
  lavender300: '#E3DCF1',
  lilac300: '#D9CCFF',
  lilac800: '#3E218C',
  lemon300: '#E4F45B',
  lemon200: '#F0F8A8',
  horchata: '#FFF5EA',
  // Ilustración (retratos de respaldo) y compatibilidad
  violet50: '#F6F3FF',
  violet100: '#ECE6FF',
  violet200: '#D9CCFF',
  violet400: '#8B6BFF',
  violet600: '#5B3DF5',
  violet700: '#4527D6',
  violet900: '#1E1147',
  cream50: '#FFFCF7',
  cream100: '#FFF7EC',
  cream200: '#F7EBDA',
  coral400: '#FF8A6B',
  coral500: '#FF6B4A',
  coral600: '#E8502F',
  coral100: '#FFE4DB',
  lime300: '#DDF77F',
  lime400: '#C8F05A',
  lime700: '#5C7A00',
  amber400: '#F7B940',
  amber100: '#FDF0D3',
  amber800: '#7A5200',
  ink900: '#25113A',
  ink600: '#5B4C6C',
  ink400: '#857A95',
  ink200: '#E3DCF1',
  white: '#FFFFFF',
  black: '#000000',
} as const;

/**
 * Colores semánticos (mismos nombres que antes, valores Verbena).
 * Contraste sobre el lienzo lavanda: ink 15:1; inkMuted 6,9:1; inkSubtle 3,6:1 (solo ≥ 13 px y no
 * esencial); primaryInk 6:1. Sobre mandarina el texto es SIEMPRE ciruela (`onPrimary`, 5,5:1): el
 * blanco no llega (3,1:1). Para texto o iconos de marca sobre fondos claros, `primaryInk`.
 */
export const colors = {
  // Lienzos
  background: palette.lavender100,
  backgroundAlt: palette.lavender200,
  surface: palette.white,
  surfaceRaised: palette.lavender50,
  night: palette.plum900,
  nightSoft: palette.plum800,
  // Texto
  ink: palette.ink900,
  inkMuted: palette.ink600,
  inkSubtle: palette.ink400,
  onPrimary: palette.plum900,
  /** Texto e iconos claros sobre fondos fuertes u oscuros (peligro, fotos, ciruela). */
  onStrong: palette.white,
  onNight: palette.horchata,
  /** Texto secundario sobre ciruela (lila, 11:1). */
  onNightMuted: palette.lilac300,
  // Marca
  primary: palette.mandarin500,
  primaryPressed: palette.mandarin600,
  /** Texto e iconos de marca sobre fondos claros (la mandarina pura no llega a 3:1). */
  primaryInk: palette.mandarin800,
  primarySoft: palette.mandarin100,
  primaryLine: palette.mandarin200,
  accent: palette.mandarin500,
  accentPressed: palette.mandarin600,
  accentSoft: palette.mandarin100,
  /** Texto legible sobre accentSoft. */
  onAccentSoft: palette.mandarin900,
  /** Comunidad, Cupidos y chispas en común. */
  lilac: palette.lilac300,
  onLilac: palette.lilac800,
  lime: palette.lemon300,
  limeSoft: palette.lemon200,
  onLime: palette.plum900,
  // Estados
  success: '#1A9A68',
  successSoft: '#DDF5EC',
  warning: palette.amber400,
  warningSoft: palette.amber100,
  onWarningSoft: palette.amber800,
  danger: '#C23A3A',
  dangerSoft: '#FCE4E5',
  /** Fondo de acciones destructivas con texto blanco (contraste AA ≥ 4.5:1). */
  dangerStrong: '#C2373C',
  dangerStrongPressed: '#A32E32',
  border: palette.lavender300,
  /** Borde de tinta de pegatinas, botones y polaroids. */
  stroke: palette.plum900,
  overlay: 'rgba(37, 17, 58, 0.55)',
  scrimTop: 'rgba(37, 17, 58, 0)',
  scrimBottom: 'rgba(37, 17, 58, 0.72)',
  /** Velo suave para leer texto/indicadores sobre la parte alta de una foto. */
  scrimTopStrong: 'rgba(37, 17, 58, 0.38)',
  /** Texto e indicadores sobre fotos. */
  onPhoto: palette.white,
  onPhotoMuted: 'rgba(255, 255, 255, 0.82)',
  /** Indicador de galería inactivo / activo sobre foto. */
  galleryDot: 'rgba(255, 255, 255, 0.45)',
  galleryDotActive: palette.white,
  /** Fondo translúcido de chips sobre foto. */
  photoChip: 'rgba(37, 17, 58, 0.48)',
} as const;

/** Acciones de evaluación. fit = «¡Flechazo!» (mandarina, texto ciruela); no_fit = blanco con borde de tinta (nunca rojo). */
export const verdictColors = {
  fit: {
    fg: palette.plum900,
    bg: palette.mandarin100,
    solid: palette.mandarin500,
    label: '¡Flechazo!',
  },
  no_fit: { fg: palette.plum900, bg: palette.ink200, solid: palette.plum900, label: 'No encajan' },
} as const;

/** Colores para retratos ilustrados (índices 0-5 en PortraitSpec). */
export const portrait = {
  skin: ['#F6D7C3', '#EBC1A0', '#D9A17A', '#B97A56', '#8D5A3B', '#5E3B27'],
  hair: ['#1F1A24', '#4A2F22', '#8A5A35', '#C99A5B', '#B5452E', '#6E6A78'],
  outfit: [
    palette.violet600,
    palette.coral500,
    palette.lime400,
    '#2F8F83',
    '#F2C14E',
    palette.ink900,
  ],
  backdrop: [
    [palette.violet200, palette.violet400],
    [palette.coral100, palette.coral400],
    [palette.lime300, '#9DD8C8'],
    [palette.cream200, '#F2C14E'],
    ['#CFE3FF', palette.violet400],
    [palette.amber100, palette.coral400],
  ],
} as const;

/**
 * Color propio de cada nivel de Cupido (R3, «Logros»): medallón, anillo y monograma. `bg` relleno,
 * `fg` cifra o inicial (≥ 3:1, texto grande), `ring` segmentos cumplidos del anillo sobre el bloque
 * noche. Limón queda para las insignias conseguidas; el nivel 2 lo comparte solo como relleno.
 */
export const levelColors = {
  1: { bg: palette.lilac300, fg: palette.plum900, ring: palette.lilac300 },
  2: { bg: palette.lemon200, fg: palette.plum900, ring: palette.lemon300 },
  3: { bg: palette.mandarin500, fg: palette.plum900, ring: palette.mandarin500 },
  4: { bg: palette.violet400, fg: palette.plum900, ring: palette.violet400 },
  5: { bg: palette.horchata, fg: palette.plum900, ring: palette.horchata },
  6: { bg: palette.plum900, fg: palette.lemon300, ring: palette.lemon300 },
} as const;

/** Anillo de nivel: grosor del trazo y separación entre segmentos (en unidades del viewBox 100). */
export const ring = {
  stroke: 7,
  gap: 13,
  track: palette.plum700,
  trackLight: palette.lavender300,
} as const;

export const spacing = {
  xxs: 2,
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  xxxl: 32,
  huge: 40,
} as const;

export const radii = { xs: 6, sm: 10, md: 16, lg: 24, xl: 28, pill: 999 } as const;

/** Borde de tinta de las piezas tipo pegatina (botones, polaroids, sellos). */
export const strokes = { hair: 1.5, ink: 2, bold: 2.5 } as const;

/** Familias cargadas en app/_layout con expo-font (@expo-google-fonts). Hasta que cargan se usa la del sistema. */
export const fonts = {
  display: 'BricolageGrotesque_800ExtraBold',
  displayBold: 'BricolageGrotesque_700Bold',
  body: 'PlusJakartaSans_400Regular',
  bodyMedium: 'PlusJakartaSans_500Medium',
  bodySemibold: 'PlusJakartaSans_600SemiBold',
  bodyBold: 'PlusJakartaSans_700Bold',
  bodyExtraBold: 'PlusJakartaSans_800ExtraBold',
} as const;

/** Escala tipográfica. Tamaños mínimos legibles: cuerpo 15, secundario 13. Nunca < 12. */
export const typography = {
  display: { fontFamily: fonts.display, fontSize: 44, lineHeight: 48, letterSpacing: -1.2 },
  h1: { fontFamily: fonts.display, fontSize: 30, lineHeight: 34, letterSpacing: -0.6 },
  h2: { fontFamily: fonts.displayBold, fontSize: 22, lineHeight: 27, letterSpacing: -0.3 },
  title: { fontFamily: fonts.bodyExtraBold, fontSize: 18, lineHeight: 23 },
  body: { fontFamily: fonts.body, fontSize: 15, lineHeight: 22 },
  bodyStrong: { fontFamily: fonts.bodySemibold, fontSize: 15, lineHeight: 22 },
  label: { fontFamily: fonts.bodyBold, fontSize: 14, lineHeight: 18 },
  caption: { fontFamily: fonts.bodyMedium, fontSize: 13, lineHeight: 18 },
  overline: {
    fontFamily: fonts.bodyExtraBold,
    fontSize: 12,
    lineHeight: 16,
    letterSpacing: 0.8,
    textTransform: 'uppercase',
  },
} satisfies Record<string, TextStyle>;

export type TypographyVariant = keyof typeof typography;

function shadow(y: number, blur: number, opacity: number, elevation: number): ViewStyle {
  return Platform.select<ViewStyle>({
    web: { boxShadow: `0px ${y}px ${blur}px rgba(37, 17, 58, ${opacity})` } as ViewStyle,
    default: {
      shadowColor: palette.plum900,
      shadowOpacity: opacity,
      shadowRadius: blur / 2,
      shadowOffset: { width: 0, height: y },
      elevation,
    },
  }) as ViewStyle;
}

/** Sombra sólida desplazada, sin desenfoque (pegatina): `x`,`y` en px. */
function sticker(x: number, y: number): ViewStyle {
  return Platform.select<ViewStyle>({
    web: { boxShadow: `${x}px ${y}px 0px ${palette.plum900}` } as ViewStyle,
    default: {
      shadowColor: palette.plum900,
      shadowOpacity: 1,
      shadowRadius: 0,
      shadowOffset: { width: x, height: y },
      elevation: 0,
    },
  }) as ViewStyle;
}

export const shadows = {
  soft: shadow(6, 18, 0.08, 3),
  card: shadow(14, 34, 0.14, 8),
  floating: shadow(16, 34, 0.28, 12),
  /** Botones y veredictos (baja 4 px). */
  sticker: sticker(0, 4),
  /** Pulsado: casi pegado. */
  stickerPressed: sticker(0, 1),
  /** Polaroids y pegatinas giradas. */
  stickerCorner: sticker(4, 5),
} as const;

/** Movimiento. Respetar «reducir movimiento»: usar `motion.reduced` (duraciones 0, sin rotación). */
export const motion = {
  fast: 150,
  base: 260,
  slow: 420,
  spring: { damping: 18, stiffness: 180, mass: 0.9 },
  swipe: {
    /** Fracción del ancho de la tarjeta a partir de la cual el swipe decide. */
    thresholdRatio: 0.28,
    /** Velocidad (px/s) que decide aunque no se alcance la distancia. */
    velocityThreshold: 900,
    maxRotationDeg: 10,
    exitDuration: 260,
  },
  /** Celebración «¡Flechazo!»: vuelo de la flecha + destello (0 con «reducir movimiento»). */
  flechazo: { arrow: 520, burst: 380, hold: 650 },
  /** Cambio de foto en galerías. */
  gallery: 180,
} as const;

export const MIN_TOUCH = 44;
/** Altura del contenido de la barra inferior (sin safe area). */
export const TAB_BAR_HEIGHT = 58;
/** Ancho máximo del contenido en pantallas grandes / escritorio. */
export const CONTENT_MAX_WIDTH = 480;
/** Relación de aspecto de las fotos de perfil (ancho / alto, 4:5 vertical). */
export const PHOTO_ASPECT = 4 / 5;
/** Altura de los indicadores de posición de una galería. */
export const GALLERY_INDICATOR_HEIGHT = 3;
/** Tamaños de icono de los avisos (Fase 12). */
export const iconSizes = { sm: 20, md: 24 } as const;
/** Contador sobre un icono (campana de avisos, Fase 12): círculo mínimo y su cifra. */
export const countBadge = { size: 18, fontSize: 11, lineHeight: 14 } as const;
