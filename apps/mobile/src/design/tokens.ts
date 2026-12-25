/**
 * cupii design tokens — ÚNICA fuente de colores, tipografía, espaciado, radios, sombras y movimiento.
 * Las pantallas no deben declarar valores literales: usan estos tokens o los componentes de `@/components`.
 * Guía: docs/DESIGN_SYSTEM.md
 */
import { Platform, type TextStyle, type ViewStyle } from 'react-native';

/** Paleta base. Violeta como color de marca; crema como lienzo; coral = «¡Flechazo!»; lima = chispas. */
export const palette = {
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
  ink900: '#1A1433',
  ink600: '#4E4766',
  ink400: '#8A84A0',
  ink200: '#E7E1EF',
  white: '#FFFFFF',
  black: '#000000',
} as const;

/**
 * Colores semánticos. Se conservan los nombres de la Fase 1 (ink, primary, accent…) con valores nuevos.
 * Contraste: ink sobre background/surface ≥ 12:1; inkMuted ≥ 6:1; onPrimary sobre primary ≥ 6:1.
 */
export const colors = {
  // Lienzos
  background: palette.cream100,
  backgroundAlt: palette.violet50,
  surface: palette.white,
  surfaceRaised: palette.cream50,
  night: palette.violet900,
  // Texto
  ink: palette.ink900,
  inkMuted: palette.ink600,
  inkSubtle: palette.ink400,
  onPrimary: palette.white,
  onNight: palette.cream50,
  // Marca
  primary: palette.violet600,
  primaryPressed: palette.violet700,
  primarySoft: palette.violet100,
  primaryLine: palette.violet200,
  accent: palette.coral500,
  accentPressed: palette.coral600,
  accentSoft: palette.coral100,
  /** Texto legible sobre accentSoft. */
  onAccentSoft: '#A3361A',
  lime: palette.lime400,
  limeSoft: palette.lime300,
  onLime: palette.ink900,
  // Estados
  success: '#12A57A',
  successSoft: '#DDF5EC',
  warning: palette.amber400,
  warningSoft: palette.amber100,
  onWarningSoft: palette.amber800,
  danger: '#E5484D',
  dangerSoft: '#FCE4E5',
  /** Fondo de acciones destructivas con texto blanco (contraste AA ≥ 4.5:1). */
  dangerStrong: '#C2373C',
  dangerStrongPressed: '#A32E32',
  border: palette.ink200,
  overlay: 'rgba(26, 20, 51, 0.55)',
  scrimTop: 'rgba(26, 20, 51, 0)',
  scrimBottom: 'rgba(26, 20, 51, 0.72)',
  /** Velo suave para leer texto/indicadores sobre la parte alta de una foto. */
  scrimTopStrong: 'rgba(26, 20, 51, 0.38)',
  /** Texto e indicadores sobre fotos. */
  onPhoto: palette.white,
  onPhotoMuted: 'rgba(255, 255, 255, 0.82)',
  /** Indicador de galería inactivo / activo sobre foto. */
  galleryDot: 'rgba(255, 255, 255, 0.45)',
  galleryDotActive: palette.white,
  /** Fondo translúcido de chips sobre foto. */
  photoChip: 'rgba(26, 20, 51, 0.48)',
} as const;

/** Acciones de evaluación. fit = «¡Flechazo!» (coral), no_fit = neutro (nunca rojo «vergüenza»). */
export const verdictColors = {
  fit: { fg: palette.white, bg: palette.coral100, solid: palette.coral500, label: '¡Flechazo!' },
  no_fit: { fg: palette.white, bg: palette.ink200, solid: palette.ink600, label: 'No encajan' },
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

export const radii = { xs: 6, sm: 10, md: 16, lg: 24, xl: 32, pill: 999 } as const;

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
    web: { boxShadow: `0px ${y}px ${blur}px rgba(30, 17, 71, ${opacity})` } as ViewStyle,
    default: {
      shadowColor: palette.violet900,
      shadowOpacity: opacity,
      shadowRadius: blur / 2,
      shadowOffset: { width: 0, height: y },
      elevation,
    },
  }) as ViewStyle;
}

export const shadows = {
  soft: shadow(6, 18, 0.08, 3),
  card: shadow(14, 36, 0.14, 8),
  floating: shadow(10, 28, 0.2, 12),
} as const;

/** Movimiento. Respetar «reducir movimiento»: usar `motion.reduced` (duraciones 0, sin rotación). */
export const motion = {
  fast: 150,
  base: 250,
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
