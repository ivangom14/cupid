import { useRouter } from 'expo-router';
import { useEffect, useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withRepeat,
  withSequence,
  withTiming,
} from 'react-native-reanimated';

import {
  AppText,
  ConnectorMark,
  FieldErrorText,
  Icon,
  Logo,
  Portrait,
  Screen,
  type IconName,
} from '@/components';
import { brand } from '@/config/brand';
import { colors, MIN_TOUCH, radii, shadows, spacing } from '@/design';
import type { ModeChoice } from '@/domain';
import { errorMessage } from '@/domain/auth';
import { ConsentCard, useSensitiveConsent } from '@/features/profile-editor/consent';
import { haptic } from '@/lib/haptics';
import { useReducedMotion } from '@/lib/motion';
import { useSession } from '@/session/SessionProvider';

import { ILLUSTRATED_PEOPLE } from './illustratedPeople';

export interface ModeOption {
  choice: ModeChoice;
  title: string;
  description: string;
  icon: IconName;
  /** Color del icono de la tarjeta y su texto. */
  tint: { bg: string; fg: string };
}

export const MODE_OPTIONS: readonly ModeOption[] = [
  {
    choice: 'cupid',
    title: 'Ser Cupido',
    description: 'Ayuda a otros a encontrar pareja',
    icon: 'sparkles',
    tint: { bg: colors.primary, fg: colors.onPrimary },
  },
  {
    choice: 'candidate',
    title: 'Encontrar pareja',
    description: 'Deja que la comunidad te ayude',
    icon: 'search',
    tint: { bg: colors.accent, fg: colors.ink },
  },
  {
    choice: 'both',
    title: 'Ambas cosas',
    description: 'Juega a ser Cupido mientras buscas pareja',
    icon: 'swap-horizontal',
    tint: { bg: colors.lime, fg: colors.onLime },
  },
];

function Float({ phase, children }: { phase: number; children: ReactNode }) {
  const reduced = useReducedMotion();
  const y = useSharedValue(0);
  useEffect(() => {
    if (reduced) {
      y.set(0);
      return;
    }
    y.value = withDelay(
      phase,
      withRepeat(
        withSequence(
          withTiming(-4, { duration: 1500, easing: Easing.inOut(Easing.quad) }),
          withTiming(4, { duration: 1500, easing: Easing.inOut(Easing.quad) }),
        ),
        -1,
        true,
      ),
    );
  }, [reduced, phase, y]);
  const style = useAnimatedStyle(() => ({ transform: [{ translateY: y.value }] }));
  return <Animated.View style={style}>{children}</Animated.View>;
}

/** Dos personas unidas por el arco de la flecha de cupido. */
function Hero({ compact }: { compact: boolean }) {
  const p = compact ? 60 : 84;
  const gap = compact ? 20 : 26;
  const connector = (p + gap) / 0.8;
  const top = connector * 0.36 + 2;
  const [first, second] = ILLUSTRATED_PEOPLE;
  if (!first || !second) return null;
  return (
    <View
      style={[styles.hero, { height: top + p + 8, width: p * 2 + gap }]}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      <View style={[styles.connector, { left: p / 2 - connector * 0.1 }]}>
        <ConnectorMark size={connector} dots={false} />
      </View>
      <View style={[styles.people, { top }]}>
        <Float phase={0}>
          <Portrait
            spec={first.spec}
            name={first.name}
            crop="head"
            radius={p / 2}
            style={[styles.bubble, { width: p, height: p }]}
          />
        </Float>
        <Float phase={700}>
          <Portrait
            spec={second.spec}
            name={second.name}
            crop="head"
            radius={p / 2}
            style={[styles.bubble, { width: p, height: p }]}
          />
        </Float>
      </View>
    </View>
  );
}

function ModeCard({ option, onPress }: { option: ModeOption; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={option.title}
      accessibilityHint={option.description}
      onPress={onPress}
      testID={`mode-${option.choice}`}
      style={({ pressed, ...rest }) => [
        styles.card,
        pressed && styles.cardPressed,
        (rest as { focused?: boolean }).focused && styles.cardFocused,
      ]}
    >
      <View style={[styles.cardIcon, { backgroundColor: option.tint.bg }]}>
        <Icon name={option.icon} size={24} color={option.tint.fg} />
      </View>
      <View style={styles.cardText}>
        <AppText variant="title">{option.title}</AppText>
        <AppText variant="caption" tone="muted">
          {option.description}
        </AppText>
      </View>
      <Icon name="chevron-forward" size={20} color={colors.inkSubtle} />
    </Pressable>
  );
}

export function WelcomeScreen() {
  const router = useRouter();
  const { setMode } = useSession();
  const { height } = useWindowDimensions();
  const compact = height < 700;

  const consent = useSensitiveConsent();
  // Cuentas: «Busco pareja» exige el consentimiento de datos sensibles antes de guardar los roles
  // (el servidor responde 403 sin él). La elección queda pendiente hasta que se acepta.
  const [pending, setPending] = useState<ModeChoice | null>(null);
  const [error, setError] = useState<string | null>(null);

  const apply = async (choice: ModeChoice) => {
    setError(null);
    try {
      await setMode(choice);
      // Primer uso: tras elegir el modo se crea el perfil (el asistente decide el resto del flujo).
      router.replace('/profile/setup');
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const choose = async (choice: ModeChoice) => {
    haptic('light');
    if (choice !== 'cupid' && !consent.granted) {
      setPending(choice);
      return;
    }
    setPending(null);
    await apply(choice);
  };

  return (
    <Screen contentStyle={styles.content}>
      <View style={styles.brand}>
        <Logo size={compact ? 112 : 136} />
        <AppText variant={compact ? 'h2' : 'h1'} accessibilityRole="header" style={styles.center}>
          {brand.slogan}
        </AppText>
      </View>
      <Hero compact={compact} />
      <AppText variant="bodyStrong" tone="muted" style={styles.center}>
        La comunidad propone parejas. Tú decides.
      </AppText>
      <View style={styles.options}>
        {MODE_OPTIONS.map((o) => (
          <ModeCard key={o.choice} option={o} onPress={() => void choose(o.choice)} />
        ))}
      </View>
      {pending ? (
        <ConsentCard
          onGrant={consent.grant}
          onGranted={() => {
            const choice = pending;
            setPending(null);
            void apply(choice);
          }}
          onDismiss={() => setPending(null)}
        />
      ) : null}
      <FieldErrorText message={error} testID="welcome-error" />
      <AppText variant="caption" tone="muted" style={styles.center}>
        Solo para mayores de {brand.minAge} años
      </AppText>
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { alignItems: 'stretch', gap: spacing.md },
  brand: { alignItems: 'center', gap: spacing.sm },
  center: { textAlign: 'center' },
  hero: { alignSelf: 'center' },
  connector: { position: 'absolute', top: 0 },
  people: {
    position: 'absolute',
    left: 0,
    right: 0,
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  bubble: { borderWidth: 3, borderColor: colors.surface, ...shadows.soft },
  options: { gap: spacing.sm + 2 },
  card: {
    minHeight: MIN_TOUCH + 28,
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    borderWidth: 1.5,
    borderColor: colors.border,
    paddingVertical: spacing.md,
    paddingHorizontal: spacing.md,
    ...shadows.soft,
  },
  cardPressed: {
    borderColor: colors.primary,
    backgroundColor: colors.primarySoft,
    transform: [{ scale: 0.98 }],
  },
  cardFocused: { borderColor: colors.stroke, borderWidth: 3 },
  cardIcon: {
    width: 48,
    height: 48,
    borderRadius: radii.pill,
    alignItems: 'center',
    justifyContent: 'center',
  },
  cardText: { flex: 1, gap: 2 },
});
