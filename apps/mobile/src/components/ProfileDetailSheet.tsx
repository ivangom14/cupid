import { useEffect, useState, type ReactNode } from 'react';
import {
  Modal,
  Platform,
  ScrollView,
  StyleSheet,
  useWindowDimensions,
  View,
  type NativeScrollEvent,
  type NativeSyntheticEvent,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, CONTENT_MAX_WIDTH, MIN_TOUCH, radii, spacing } from '@/design';
import type { PublicProfile } from '@/domain';

import { AppText } from './AppText';
import { Chip } from './Chip';
import { IconButton } from './IconButton';
import { PhotoGallery } from './PhotoGallery';

interface Props {
  profile: PublicProfile | null;
  visible: boolean;
  onClose: () => void;
  /** Acciones fijas en la parte inferior (p. ej. «Me interesa» / «Descartar»). */
  footer?: ReactNode;
  /** Línea de contexto sobre el nombre (p. ej. «Propuesta de la comunidad»). */
  context?: string;
  /**
   * Muestra «A unos N km de ti». Solo tiene sentido en «Para ti»: en el modo Cupido la distancia
   * sería ambigua (¿respecto a quién?), así que por defecto no se muestra.
   */
  showDistance?: boolean;
  /** Acción discreta a la derecha de la barra superior (p. ej. el menú «⋯» de seguridad). */
  headerAction?: ReactNode;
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

/**
 * Perfil a pantalla completa. Cierra con botón, atrás (Android) o Escape (web).
 * El botón de cerrar vive en una barra superior FIJA, fuera del ScrollView y con fondo propio: el contenido
 * se desplaza por debajo de la barra, así que nada puede quedar tapado por el botón ni el botón sobre texto.
 * El nombre aparece en la barra cuando la foto sale de pantalla.
 */
export function ProfileDetailSheet({
  profile,
  visible,
  onClose,
  footer,
  context,
  showDistance = false,
  headerAction,
}: Props) {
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
        <SheetBody
          profile={profile}
          onClose={onClose}
          footer={footer}
          context={context}
          showDistance={showDistance}
          headerAction={headerAction}
        />
      ) : null}
    </Modal>
  );
}

function SheetBody({
  profile,
  onClose,
  footer,
  context,
  showDistance,
  headerAction,
}: Omit<Props, 'profile' | 'visible'> & { profile: PublicProfile }) {
  const insets = useSafeAreaInsets();
  const { width: winWidth, height: winHeight } = useWindowDimensions();
  const width = Math.min(winWidth, CONTENT_MAX_WIDTH);
  const photoWidth = width - spacing.lg * 2;
  const photoHeight = Math.min(Math.round(photoWidth * 1.25), Math.round(winHeight * 0.55));
  const [pastPhoto, setPastPhoto] = useState(false);

  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const onScroll = (e: NativeSyntheticEvent<NativeScrollEvent>) =>
    setPastPhoto(e.nativeEvent.contentOffset.y > photoHeight - MIN_TOUCH);

  const km = profile.distanceKm != null ? Math.max(1, Math.round(profile.distanceKm)) : null;

  return (
    <View style={styles.root} testID="profile-detail-sheet">
      <View
        style={[styles.bar, { paddingTop: insets.top + spacing.sm }, pastPhoto && styles.barLine]}
      >
        <View style={[styles.barInner, { width }]}>
          <IconButton
            icon="close"
            label="Cerrar perfil"
            onPress={onClose}
            size="sm"
            testID="profile-detail-close"
          />
          <AppText
            variant="title"
            numberOfLines={1}
            style={[styles.barTitle, !pastPhoto && styles.hidden]}
            accessibilityElementsHidden={!pastPhoto}
            importantForAccessibility={pastPhoto ? 'auto' : 'no-hide-descendants'}
            testID="profile-detail-bar-title"
          >
            {profile.displayName}
          </AppText>
          {headerAction}
        </View>
      </View>

      <ScrollView
        style={styles.flex}
        contentContainerStyle={styles.scroll}
        showsVerticalScrollIndicator={false}
        onScroll={onScroll}
        scrollEventThrottle={16}
        testID="profile-detail-scroll"
      >
        <View style={[styles.content, { width }]}>
          <PhotoGallery
            profile={profile}
            radius={radii.lg}
            style={{ width: photoWidth, height: photoHeight, alignSelf: 'center' }}
            testID="profile-detail-gallery"
          />

          <View style={styles.body}>
            <View style={styles.head}>
              {context ? (
                <AppText variant="caption" tone="primary">
                  {context}
                </AppText>
              ) : null}
              <AppText variant="h1" accessibilityRole="header">
                {profile.displayName}, {profile.age}
              </AppText>
              <AppText tone="muted">{profile.city}</AppText>
              {profile.occupation ? <AppText tone="muted">{profile.occupation}</AppText> : null}
              {showDistance && km != null ? (
                <AppText variant="caption" tone="subtle">
                  {`A unos ${km} km de ti`}
                </AppText>
              ) : null}
            </View>

            {profile.bio ? <AppText>{profile.bio}</AppText> : null}

            {profile.prompts.length > 0 ? (
              <View>
                {profile.prompts.map((p, i) => (
                  <View key={p.id} style={[styles.prompt, i > 0 && styles.promptLine]}>
                    <AppText variant="caption" tone="muted">
                      {p.question}
                    </AppText>
                    <AppText variant="h2">{p.answer}</AppText>
                  </View>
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
                    <Chip key={i} label={i} />
                  ))}
                </View>
              </Section>
            ) : null}

            {profile.traits && profile.traits.length > 0 ? (
              <Section title="Personalidad">
                <View style={styles.chips}>
                  {profile.traits.map((i) => (
                    <Chip key={i} label={i} />
                  ))}
                </View>
              </Section>
            ) : null}

            {profile.isSynthetic ? (
              <AppText variant="caption" tone="subtle">
                Perfil ficticio para la demo
              </AppText>
            ) : null}
          </View>
        </View>
      </ScrollView>

      {footer ? (
        <View style={[styles.footer, { paddingBottom: Math.max(insets.bottom, spacing.md) }]}>
          <View style={[styles.footerInner, { width }]}>{footer}</View>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  flex: { flex: 1 },
  bar: {
    backgroundColor: colors.background,
    alignItems: 'center',
    paddingBottom: spacing.xs,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: 'transparent',
  },
  barLine: { borderBottomColor: colors.border },
  barInner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    paddingHorizontal: spacing.lg,
  },
  barTitle: { flex: 1 },
  hidden: { opacity: 0 },
  scroll: { paddingBottom: spacing.xxxl },
  content: { alignSelf: 'center', gap: spacing.lg },
  body: { paddingHorizontal: spacing.lg, gap: spacing.xl },
  head: { gap: spacing.xs },
  section: { gap: spacing.sm },
  prompt: { gap: spacing.xs, paddingVertical: spacing.lg },
  promptLine: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  footer: {
    backgroundColor: colors.background,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
    paddingTop: spacing.md,
    alignItems: 'center',
  },
  footerInner: { paddingHorizontal: spacing.lg },
});
