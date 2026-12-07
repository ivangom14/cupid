import { useEffect, useRef, useState, type ReactNode } from 'react';
import {
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  useWindowDimensions,
  View,
  type NativeScrollEvent,
  type NativeSyntheticEvent,
  type ScrollViewInstance,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, CONTENT_MAX_WIDTH, radii, spacing } from '@/design';
import { intentLabel, type PublicProfile } from '@/domain';

import { AppText } from './AppText';
import { Card } from './Card';
import { Chip } from './Chip';
import { IconButton } from './IconButton';
import { Portrait } from './Portrait';

interface Props {
  profile: PublicProfile | null;
  visible: boolean;
  onClose: () => void;
  /** Acciones fijas en la parte inferior (p. ej. «Me interesa» / «Ahora no»). */
  footer?: ReactNode;
  /** Línea de contexto bajo el nombre (p. ej. «Propuesta por la comunidad»). */
  context?: string;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View style={styles.section}>
      <AppText variant="overline" tone="subtle" accessibilityRole="header">
        {title}
      </AppText>
      {children}
    </View>
  );
}

/** Vista ampliada del perfil a pantalla completa. Cierra con botón, atrás (Android) o Escape (web). */
export function ProfileDetailSheet({ profile, visible, onClose, footer, context }: Props) {
  if (!profile) return null;
  return (
    <Modal
      visible={visible}
      animationType="slide"
      onRequestClose={onClose}
      statusBarTranslucent
      accessibilityViewIsModal
    >
      {visible ? (
        <SheetBody profile={profile} onClose={onClose} footer={footer} context={context} />
      ) : null}
    </Modal>
  );
}

function SheetBody({
  profile,
  onClose,
  footer,
  context,
}: Omit<Props, 'profile' | 'visible'> & { profile: PublicProfile }) {
  const insets = useSafeAreaInsets();
  const { width: winWidth, height: winHeight } = useWindowDimensions();
  const width = Math.min(winWidth, CONTENT_MAX_WIDTH);
  const heroHeight = Math.min(Math.round(width * 1.25), Math.round(winHeight * 0.56));
  const [page, setPage] = useState(0);
  const carousel = useRef<ScrollViewInstance>(null);

  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const count = profile.portraits.length;

  const goTo = (index: number) => {
    const next = Math.max(0, Math.min(count - 1, index));
    setPage(next);
    carousel.current?.scrollTo({ x: next * width, animated: true });
  };
  const onScrollEnd = (e: NativeSyntheticEvent<NativeScrollEvent>) =>
    setPage(Math.round(e.nativeEvent.contentOffset.x / width));

  const distance =
    profile.distanceKm != null ? ` · a unos ${Math.max(1, Math.round(profile.distanceKm))} km` : '';

  return (
    <>
      <View style={styles.root} testID="profile-detail-sheet">
        <ScrollView
          style={styles.flex}
          contentContainerStyle={styles.scroll}
          showsVerticalScrollIndicator={false}
        >
          <View style={{ width, height: heroHeight, alignSelf: 'center' }}>
            <ScrollView
              ref={carousel}
              horizontal
              pagingEnabled
              showsHorizontalScrollIndicator={false}
              onMomentumScrollEnd={onScrollEnd}
              scrollEventThrottle={16}
              accessibilityLabel={`Retratos de ${profile.displayName}`}
            >
              {profile.portraits.map((spec, i) => (
                <Pressable
                  key={`${spec.seed}-${i}`}
                  disabled={count < 2}
                  accessibilityRole={count > 1 ? 'button' : 'image'}
                  accessibilityLabel={
                    count > 1
                      ? `Retrato ${i + 1} de ${count}. Pulsa para ver el siguiente`
                      : undefined
                  }
                  onPress={(e) => goTo(e.nativeEvent.locationX < width / 2 ? i - 1 : i + 1)}
                  style={{ width, height: heroHeight }}
                >
                  <Portrait
                    spec={spec}
                    name={profile.displayName}
                    style={StyleSheet.absoluteFill}
                  />
                </Pressable>
              ))}
            </ScrollView>
            {count > 1 ? (
              <View
                style={[styles.dots, { top: insets.top + spacing.sm + 20 }]}
                accessibilityLabel={`Retrato ${page + 1} de ${count}`}
                accessible
                pointerEvents="none"
              >
                {profile.portraits.map((_, i) => (
                  <View key={i} style={[styles.dot, i === page && styles.dotActive]} />
                ))}
              </View>
            ) : null}
            <View style={styles.fictional} pointerEvents="none">
              <AppText variant="overline" tone="onNight" style={styles.fictionalText}>
                Perfil ficticio
              </AppText>
            </View>
          </View>

          <View style={[styles.body, { width }]}>
            <View style={styles.head}>
              {context ? (
                <AppText variant="caption" tone="primary">
                  {context}
                </AppText>
              ) : null}
              <AppText variant="h1" accessibilityRole="header">
                {profile.displayName}, {profile.age}
              </AppText>
              <AppText tone="muted">
                {profile.city}
                {distance}
                {profile.occupation ? ` · ${profile.occupation}` : ''}
              </AppText>
              <AppText variant="title" style={styles.tagline}>
                {profile.tagline}
              </AppText>
            </View>

            <Section title="Sobre mí">
              <AppText>{profile.bio}</AppText>
            </Section>

            {profile.lookingFor || profile.relationshipIntent ? (
              <Section title="Qué busca">
                {profile.relationshipIntent ? (
                  <Chip tone="accent" label={intentLabel(profile.relationshipIntent)} />
                ) : null}
                {profile.lookingFor ? <AppText>{profile.lookingFor}</AppText> : null}
              </Section>
            ) : null}

            {profile.idealPlan ? (
              <Section title="Plan ideal">
                <AppText>{profile.idealPlan}</AppText>
              </Section>
            ) : null}

            {profile.prompts.length > 0 ? (
              <View style={styles.section}>
                {profile.prompts.map((p) => (
                  <Card key={p.id} style={styles.prompt}>
                    <AppText variant="overline" tone="primary">
                      {p.question}
                    </AppText>
                    <AppText variant="h2">{p.answer}</AppText>
                  </Card>
                ))}
              </View>
            ) : null}

            {profile.interests.length > 0 ? (
              <Section title="Intereses">
                <View style={styles.chips}>
                  {profile.interests.map((i) => (
                    <Chip key={i} label={i} />
                  ))}
                </View>
              </Section>
            ) : null}

            {profile.lifestyle.length > 0 ? (
              <Section title="Estilo de vida">
                <View style={styles.chips}>
                  {profile.lifestyle.map((i) => (
                    <Chip key={i} label={i} tone="outline" />
                  ))}
                </View>
              </Section>
            ) : null}

            <AppText variant="caption" tone="subtle">
              Perfil ficticio con retratos ilustrados, creado para la demo.
            </AppText>
          </View>
        </ScrollView>

        <View style={[styles.closeWrap, { top: insets.top + spacing.sm }]}>
          <IconButton
            icon="close"
            label="Cerrar perfil"
            onPress={onClose}
            size="sm"
            testID="profile-detail-close"
          />
        </View>

        {footer ? (
          <View style={[styles.footer, { paddingBottom: Math.max(insets.bottom, spacing.md) }]}>
            <View style={[styles.footerInner, { width }]}>{footer}</View>
          </View>
        ) : null}
      </View>
    </>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  flex: { flex: 1 },
  scroll: { paddingBottom: spacing.xxxl },
  closeWrap: { position: 'absolute', right: spacing.lg },
  dots: {
    position: 'absolute',
    left: spacing.lg,
    right: spacing.huge + spacing.xxxl,
    flexDirection: 'row',
    gap: spacing.xs,
  },
  dot: { flex: 1, height: 4, borderRadius: radii.pill, backgroundColor: colors.overlay },
  dotActive: { backgroundColor: colors.surface },
  fictional: {
    position: 'absolute',
    left: spacing.lg,
    bottom: spacing.lg,
    backgroundColor: colors.overlay,
    borderRadius: radii.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
  },
  fictionalText: { fontSize: 12, lineHeight: 16 },
  body: {
    alignSelf: 'center',
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.xl,
    gap: spacing.xl,
  },
  head: { gap: spacing.xs },
  tagline: { marginTop: spacing.xs },
  section: { gap: spacing.sm },
  prompt: { gap: spacing.xs },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  footer: {
    backgroundColor: colors.surface,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingTop: spacing.md,
    alignItems: 'center',
  },
  footerInner: { paddingHorizontal: spacing.lg },
});
