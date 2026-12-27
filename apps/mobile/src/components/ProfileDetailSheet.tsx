import { useEffect, useState, type ReactNode } from 'react';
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
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, CONTENT_MAX_WIDTH, MIN_TOUCH, radii, shadows, spacing, strokes } from '@/design';
import type { PublicProfile } from '@/domain';
import { useFocusVisible } from '@/platform';

import { AppText } from './AppText';
import { Chip } from './Chip';
import { FlechazoMark } from './FlechazoMark';
import { Icon } from './Icon';
import { IconButton } from './IconButton';
import { pressFeedback, type PressState } from './interaction';
import { PhotoGallery } from './PhotoGallery';
import { ProfilePhoto } from './ProfilePhoto';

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
  /**
   * Modo Cupido: la pareja que se valora. Añade pestañas para comparar a las dos personas, sus
   * chispas en común y un acceso a la otra persona. `onSelectProfile` cambia de pestaña.
   */
  pair?: { first: PublicProfile; second: PublicProfile };
  onSelectProfile?: (profile: PublicProfile) => void;
}

const AVATAR = 28;
const DUO = 44;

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
  pair,
  onSelectProfile,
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
          pair={pair}
          onSelectProfile={onSelectProfile}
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
  pair,
  onSelectProfile,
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
  const companion =
    pair && onSelectProfile
      ? pair.first.id === profile.id
        ? pair.second
        : pair.second.id === profile.id
          ? pair.first
          : null
      : null;
  const shared = companion ? profile.interests.filter((i) => companion.interests.includes(i)) : [];
  const own = profile.interests.filter((i) => !shared.includes(i));
  const extraPhotos = [1, 2].filter((i) => i < profile.photos.length);
  const polaroidWidth = Math.round(photoWidth * 0.78);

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
          {companion && pair ? (
            <View style={styles.tabs} accessibilityRole="tablist">
              {[pair.first, pair.second].map((p) => (
                <PairTab
                  key={p.id}
                  person={p}
                  selected={p.id === profile.id}
                  onPress={() => onSelectProfile?.(p)}
                />
              ))}
            </View>
          ) : null}
          <AppText
            variant="title"
            numberOfLines={1}
            style={[
              styles.barTitle,
              (!pastPhoto || companion) && styles.hidden,
              companion && styles.collapsed,
            ]}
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
            style={[styles.hero, { width: photoWidth, height: photoHeight }]}
            testID="profile-detail-gallery"
          />

          <View style={styles.body}>
            <View style={styles.head}>
              {context ? (
                <AppText variant="caption" tone="primary">
                  {context}
                </AppText>
              ) : null}
              <AppText variant="display" accessibilityRole="header" style={styles.name}>
                {profile.displayName}, {profile.age}
              </AppText>
              <View style={styles.facts}>
                <Fact icon="location-outline" text={profile.city} />
                {profile.occupation ? (
                  <Fact icon="briefcase-outline" text={profile.occupation} />
                ) : null}
              </View>
              {showDistance && km != null ? (
                <AppText variant="caption" tone="subtle">
                  {`A unos ${km} km de ti`}
                </AppText>
              ) : null}
            </View>

            {profile.tagline ? (
              <View style={styles.quote}>
                <AppText style={styles.quoteMark} aria-hidden>
                  “
                </AppText>
                <AppText variant="h2" tone="onNight">
                  {profile.tagline}
                </AppText>
              </View>
            ) : null}

            {profile.bio ? <AppText>{profile.bio}</AppText> : null}

            {companion ? (
              <View style={styles.shared} testID="profile-detail-shared">
                <View style={styles.duo} aria-hidden>
                  <ProfilePhoto
                    profile={profile}
                    crop="head"
                    radius={DUO / 2}
                    style={styles.duoPhoto}
                  />
                  <View style={styles.duoMark}>
                    <FlechazoMark size={22} tone="onLight" sparkle={false} />
                  </View>
                  <ProfilePhoto
                    profile={companion}
                    crop="head"
                    radius={DUO / 2}
                    style={styles.duoPhoto}
                  />
                </View>
                <AppText variant="h2">
                  {shared.length === 0
                    ? `Sin aficiones en común con ${companion.displayName}`
                    : `${shared.length} ${shared.length === 1 ? 'chispa' : 'chispas'} con ${companion.displayName}`}
                </AppText>
                {shared.length > 0 ? (
                  <View style={styles.chips}>
                    {shared.map((i) => (
                      <Chip key={i} label={i} icon="sparkles-outline" />
                    ))}
                  </View>
                ) : (
                  <AppText variant="caption" tone="muted">
                    Decide con tu intuición: a veces lo distinto encaja.
                  </AppText>
                )}
              </View>
            ) : null}

            {profile.prompts.length > 0 ? (
              <View style={styles.prompts}>
                {profile.prompts.map((p, i) => (
                  <View key={p.id} style={styles.prompts}>
                    {extraPhotos[i] !== undefined ? (
                      <View
                        style={[
                          styles.polaroid,
                          { width: polaroidWidth },
                          i % 2 === 0 ? styles.polaroidLeft : styles.polaroidRight,
                        ]}
                        aria-hidden
                        accessibilityElementsHidden
                        importantForAccessibility="no-hide-descendants"
                      >
                        <ProfilePhoto
                          profile={profile}
                          index={extraPhotos[i]}
                          radius={radii.sm - 4}
                          style={{ width: '100%', height: Math.round(polaroidWidth * 1.1) }}
                        />
                      </View>
                    ) : null}
                    <View
                      style={[styles.prompt, i % 2 === 0 ? styles.promptLilac : styles.promptLime]}
                    >
                      <AppText variant="overline" tone={i % 2 === 0 ? 'onLilac' : 'default'}>
                        {p.question}
                      </AppText>
                      <AppText variant="h2" tone={i % 2 === 0 ? 'onLilac' : 'default'}>
                        {p.answer}
                      </AppText>
                    </View>
                  </View>
                ))}
              </View>
            ) : null}

            {profile.interests.length > 0 ? (
              <Section title="Intereses">
                <View style={styles.chips}>
                  {(companion ? own : profile.interests).map((i) => (
                    <Chip key={i} label={i} tone="outline" />
                  ))}
                  {companion && own.length === 0 ? (
                    <AppText variant="caption" tone="muted">
                      Todas sus aficiones las comparte con {companion.displayName}.
                    </AppText>
                  ) : null}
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

            {companion ? (
              <NextPerson person={companion} onPress={() => onSelectProfile?.(companion)} />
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

function Fact({ icon, text }: { icon: 'location-outline' | 'briefcase-outline'; text: string }) {
  return (
    <View style={styles.fact}>
      <Icon name={icon} size={15} color={colors.inkMuted} />
      <AppText variant="caption" tone="muted">
        {text}
      </AppText>
    </View>
  );
}

function PairTab({
  person,
  selected,
  onPress,
}: {
  person: PublicProfile;
  selected: boolean;
  onPress: () => void;
}) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="tab"
      accessibilityLabel={`Ver a ${person.displayName}`}
      aria-selected={selected}
      onPress={onPress}
      testID={`profile-detail-tab-${person.id}`}
      {...focusProps}
      style={(state: PressState) => [
        styles.tab,
        selected && styles.tabOn,
        pressFeedback(state, 0.97, focusVisible),
      ]}
    >
      <ProfilePhoto profile={person} crop="head" radius={AVATAR / 2} style={styles.tabPhoto} />
      <AppText variant="label" tone={selected ? 'default' : 'muted'} numberOfLines={1}>
        {person.displayName}
      </AppText>
    </Pressable>
  );
}

function NextPerson({ person, onPress }: { person: PublicProfile; onPress: () => void }) {
  const { focusVisible, focusProps } = useFocusVisible();
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Ver a ${person.displayName}`}
      onPress={onPress}
      testID="profile-detail-next"
      {...focusProps}
      style={(state: PressState) => [styles.next, pressFeedback(state, 0.98, focusVisible)]}
    >
      <ProfilePhoto profile={person} crop="head" radius={DUO / 2} style={styles.duoPhoto} />
      <AppText style={styles.flex}>
        Ver a <AppText variant="bodyStrong">{person.displayName}</AppText>
      </AppText>
      <Icon name="chevron-forward" size={20} color={colors.ink} />
    </Pressable>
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
  collapsed: { position: 'absolute', width: 0 },
  tabs: {
    flex: 1,
    flexDirection: 'row',
    gap: spacing.xs,
    padding: spacing.xs,
    borderRadius: radii.pill,
    backgroundColor: colors.backgroundAlt,
  },
  tab: {
    flex: 1,
    minHeight: MIN_TOUCH - spacing.xs,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.sm,
    paddingHorizontal: spacing.sm,
    borderRadius: radii.pill,
  },
  tabOn: { backgroundColor: colors.surface, ...shadows.soft },
  tabPhoto: { width: AVATAR, height: AVATAR, borderRadius: AVATAR / 2, overflow: 'hidden' },
  hero: {
    alignSelf: 'center',
    borderWidth: strokes.bold,
    borderColor: colors.stroke,
    borderRadius: radii.lg,
  },
  name: { fontSize: 38, lineHeight: 42 },
  facts: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs, marginTop: spacing.xs },
  fact: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radii.pill,
    backgroundColor: colors.surface,
    borderWidth: strokes.hair,
    borderColor: colors.border,
  },
  quote: {
    paddingTop: spacing.xxxl + spacing.md,
    paddingBottom: spacing.xl,
    paddingHorizontal: spacing.xl,
    borderRadius: radii.xl,
    backgroundColor: colors.night,
  },
  quoteMark: {
    position: 'absolute',
    top: spacing.xs,
    left: spacing.lg,
    fontSize: 64,
    lineHeight: 72,
    color: colors.primary,
    fontWeight: '900',
  },
  shared: {
    gap: spacing.sm,
    padding: spacing.lg,
    borderRadius: radii.xl,
    backgroundColor: colors.surface,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
  },
  duo: { flexDirection: 'row', alignItems: 'center' },
  duoPhoto: { width: DUO, height: DUO, borderRadius: DUO / 2, overflow: 'hidden' },
  duoMark: {
    width: 36,
    height: 36,
    marginHorizontal: -spacing.sm,
    zIndex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 18,
    backgroundColor: colors.surface,
    borderWidth: strokes.hair,
    borderColor: colors.border,
  },
  prompts: { gap: spacing.lg },
  polaroid: {
    padding: spacing.sm,
    paddingBottom: spacing.xxl,
    backgroundColor: colors.surface,
    borderRadius: radii.sm,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    ...shadows.stickerCorner,
  },
  polaroidLeft: { transform: [{ rotate: '-2.5deg' }], marginLeft: spacing.xs },
  polaroidRight: {
    transform: [{ rotate: '2.5deg' }],
    alignSelf: 'flex-end',
    marginRight: spacing.xs,
  },
  promptLilac: { backgroundColor: colors.lilac },
  promptLime: {
    backgroundColor: colors.lime,
    borderWidth: strokes.ink,
    borderColor: colors.stroke,
    ...shadows.stickerCorner,
  },
  next: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.sm,
    paddingRight: spacing.lg,
    borderRadius: radii.pill,
    backgroundColor: colors.surface,
    borderWidth: strokes.hair,
    borderColor: colors.border,
  },
  scroll: { paddingBottom: spacing.xxxl },
  content: { alignSelf: 'center', gap: spacing.lg },
  body: { paddingHorizontal: spacing.lg, gap: spacing.xl },
  head: { gap: spacing.xs },
  section: { gap: spacing.sm },
  prompt: { gap: spacing.sm, padding: spacing.xl, borderRadius: radii.xl },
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
