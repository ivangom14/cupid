import { Platform, type TextStyle, type ViewStyle } from 'react-native';

export const colors = {
  ink: '#17133A',
  inkMuted: '#5A5677',
  background: '#F6F4FF',
  surface: '#FFFFFF',
  primary: '#5B3DF5',
  primaryPressed: '#4628D9',
  primarySoft: '#ECE8FF',
  onPrimary: '#FFFFFF',
  accent: '#FF7A3D',
  accentSoft: '#FFE6D9',
  lime: '#C8F560',
  success: '#12A57A',
  successSoft: '#DDF5EC',
  warning: '#E8A317',
  warningSoft: '#FCF0D2',
  danger: '#E5484D',
  dangerSoft: '#FCE4E5',
  border: '#E4E0F5',
} as const;

export const verdictColors = {
  fit: { fg: '#0B7A5A', bg: colors.successSoft, solid: colors.success },
  unsure: { fg: '#8A5F00', bg: colors.warningSoft, solid: colors.warning },
  no_fit: { fg: colors.inkMuted, bg: '#ECEAF4', solid: colors.inkMuted },
} as const;

export const spacing = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  xxxl: 32,
  huge: 40,
} as const;

export const radii = { sm: 8, md: 14, lg: 22, pill: 999 } as const;

export const typography = {
  display: { fontSize: 40, lineHeight: 46, fontWeight: '900', letterSpacing: -1 },
  h1: { fontSize: 26, lineHeight: 32, fontWeight: '800' },
  h2: { fontSize: 19, lineHeight: 25, fontWeight: '700' },
  body: { fontSize: 15, lineHeight: 22, fontWeight: '400' },
  caption: { fontSize: 12.5, lineHeight: 17, fontWeight: '500' },
  label: { fontSize: 14, lineHeight: 18, fontWeight: '700' },
} satisfies Record<string, TextStyle>;

export const shadows = {
  soft: Platform.select<ViewStyle>({
    web: { boxShadow: '0px 6px 18px rgba(23, 19, 58, 0.08)' } as ViewStyle,
    default: {
      shadowColor: '#17133A',
      shadowOpacity: 0.08,
      shadowRadius: 14,
      shadowOffset: { width: 0, height: 6 },
      elevation: 3,
    },
  }) as ViewStyle,
} as const;

export const MIN_TOUCH = 44;
