import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { Screen } from '@/components';
import { brand } from '@/config/brand';
import { colors, MIN_TOUCH, radii, shadows, spacing, typography } from '@/design';
import { firstAllowedTab, rolesFromChoice, type ModeChoice } from '@/domain';
import { useSession } from '@/session/SessionProvider';

export const MODE_OPTIONS: readonly {
  choice: ModeChoice;
  title: string;
  description: string;
}[] = [
  {
    choice: 'cupid',
    title: 'Quiero ser Cupido',
    description: 'Evalúa si dos personas encajan y ayuda a la comunidad.',
  },
  {
    choice: 'candidate',
    title: 'Quiero encontrar pareja',
    description: 'Recibe propuestas de personas que la comunidad cree afines.',
  },
  {
    choice: 'both',
    title: 'Quiero ambas cosas',
    description: 'Ayuda a otros y recibe también tus propias recomendaciones.',
  },
];

export function WelcomeScreen() {
  const router = useRouter();
  const { setMode } = useSession();

  const choose = async (choice: ModeChoice) => {
    await setMode(choice);
    router.replace(`/${firstAllowedTab(rolesFromChoice(choice))}`);
  };

  return (
    <Screen>
      <View style={styles.hero}>
        <Text style={styles.wordmark} accessibilityRole="header">
          {brand.name}
        </Text>
        <Text style={styles.slogan}>{brand.slogan}</Text>
      </View>
      <Text style={styles.intro}>
        En cupii la comunidad propone y evalúa posibles parejas. Tú decides siempre.
      </Text>
      <View style={styles.options}>
        {MODE_OPTIONS.map((o) => (
          <Pressable
            key={o.choice}
            accessibilityRole="button"
            accessibilityLabel={o.title}
            accessibilityHint={o.description}
            onPress={() => void choose(o.choice)}
            style={({ pressed }) => [styles.option, pressed && styles.optionPressed]}
          >
            <Text style={styles.optionTitle}>{o.title}</Text>
            <Text style={styles.optionDesc}>{o.description}</Text>
          </Pressable>
        ))}
      </View>
      <Text style={styles.age}>Solo para mayores de {brand.minAge} años</Text>
    </Screen>
  );
}

const styles = StyleSheet.create({
  hero: { gap: spacing.xs, paddingTop: spacing.xxl },
  wordmark: { ...typography.display, fontSize: 56, lineHeight: 62, color: colors.primary },
  slogan: { ...typography.h2, color: colors.ink },
  intro: { ...typography.body, color: colors.inkMuted },
  options: { gap: spacing.md },
  option: {
    minHeight: MIN_TOUCH * 2,
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    borderWidth: 2,
    borderColor: colors.border,
    padding: spacing.xl,
    gap: spacing.xs,
    ...shadows.soft,
  },
  optionPressed: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  optionTitle: { ...typography.h2, color: colors.ink },
  optionDesc: { ...typography.body, color: colors.inkMuted },
  age: { ...typography.caption, color: colors.inkMuted, textAlign: 'center' },
});
