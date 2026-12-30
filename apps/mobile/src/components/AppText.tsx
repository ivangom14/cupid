import { Platform, Text, type TextProps } from 'react-native';

import { colors, typography, type TypographyVariant } from '@/design';

export type TextTone =
  | 'default'
  | 'muted'
  | 'subtle'
  | 'primary'
  | 'accent'
  | 'onPrimary'
  | 'onStrong'
  | 'onNight'
  | 'onNightMuted'
  | 'onAccentSoft'
  | 'onLilac';

const WEB_FALLBACK = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";

export const toneColors: Record<TextTone, string> = {
  default: colors.ink,
  muted: colors.inkMuted,
  subtle: colors.inkSubtle,
  primary: colors.primaryInk,
  accent: colors.primaryInk,
  onPrimary: colors.onPrimary,
  onStrong: colors.onStrong,
  onNight: colors.onNight,
  onNightMuted: colors.onNightMuted,
  onAccentSoft: colors.onAccentSoft,
  onLilac: colors.onLilac,
};

export interface AppTextProps extends TextProps {
  variant?: TypographyVariant;
  tone?: TextTone;
}

/** Único componente de texto de la app: tipografía y color salen siempre de los tokens. */
export function AppText({ variant = 'body', tone = 'default', style, ...rest }: AppTextProps) {
  const base = typography[variant];
  return (
    <Text
      {...rest}
      style={[
        base,
        // En web, una familia aún sin cargar cae a serif: se añade una pila de respaldo sans-serif.
        Platform.OS === 'web' ? { fontFamily: `${base.fontFamily}, ${WEB_FALLBACK}` } : null,
        { color: toneColors[tone] },
        style,
      ]}
    />
  );
}
