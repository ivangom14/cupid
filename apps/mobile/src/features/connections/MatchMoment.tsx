import { useEffect, useMemo, useRef } from 'react';
import { Modal, StyleSheet, useWindowDimensions, View } from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withTiming,
} from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppText, Button, FlechazoMark, LoadingState, Logo, ProfilePhoto } from '@/components';
import { colors, CONTENT_MAX_WIDTH, motion, radii, spacing, strokes } from '@/design';
import { useMyProfile } from '@/features/profile-editor/hooks';
import { photosAsProfile } from '@/features/profile-photos';
import { useReducedMotion } from '@/lib/motion';

import { useConnection, useConnectionsRepository } from './hooks';

interface Props {
  /** Id de un match REAL creado por el servidor (recibo de la aceptación o `celebrate` de la lista). */
  matchId: string | null;
  /** Una vez registrada la celebración en el servidor. */
  onCelebrated?: () => void;
  onClose: () => void;
  onViewConnection: (matchId: string) => void;
}

/** Entrada breve: las dos fotos se acercan y aparece el símbolo. Con «reducir movimiento», sin desplazamientos. */
const ENTER_MS = motion.slow;
/** Lado de cada foto: el menor entre un 38 % del ancho útil y tres módulos de 40 px. */
const PHOTO_MAX = spacing.huge * 3;

/**
 * «¡Habéis conectado!»: solo existe si el servidor creó el match. Se muestra una vez por persona
 * (al abrirse registra `POST /matches/{id}/celebrated`). Sin botón de mensajes: el chat llega en
 * la Fase 9. La comunidad aparece como contexto, sin cifras.
 */
export function MatchMoment({ matchId, onCelebrated, onClose, onViewConnection }: Props) {
  const repo = useConnectionsRepository();
  const detail = useConnection(matchId);
  const mine = useMyProfile();
  const reduced = useReducedMotion();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const progress = useSharedValue(reduced ? 1 : 0);
  const sent = useRef<string | null>(null);

  // Una sola vez por match: el servidor es idempotente, pero no hace falta repetir la petición.
  useEffect(() => {
    if (!matchId || !repo || sent.current === matchId) return;
    sent.current = matchId;
    repo
      .markCelebrated(matchId)
      .then(() => onCelebrated?.())
      .catch(() => undefined);
  }, [matchId, repo, onCelebrated]);

  useEffect(() => {
    if (!matchId) return;
    if (reduced) {
      progress.set(1);
      return;
    }
    progress.set(0);
    progress.set(
      withDelay(motion.fast, withTiming(1, { duration: ENTER_MS, easing: Easing.linear })),
    );
  }, [matchId, reduced, progress]);

  const side = Math.min(
    PHOTO_MAX,
    Math.round((Math.min(width, CONTENT_MAX_WIDTH) - spacing.xxl * 2) * 0.38),
  );
  const shift = side / 2;
  const leftStyle = useAnimatedStyle(() => ({
    opacity: progress.get(),
    transform: [{ translateX: -shift * (1 - progress.get()) }],
  }));
  const rightStyle = useAnimatedStyle(() => ({
    opacity: progress.get(),
    transform: [{ translateX: shift * (1 - progress.get()) }],
  }));
  const markStyle = useAnimatedStyle(() => ({
    opacity: progress.get(),
    transform: [{ scale: 0.6 + 0.4 * progress.get() }],
  }));

  const myProfile = useMemo(
    () => (mine.data ? photosAsProfile(mine.data.photos, mine.data.basics.firstName) : null),
    [mine.data],
  );
  const other = detail.data?.profile ?? null;
  const unavailable = detail.isError || (detail.data !== undefined && other === null);

  return (
    <Modal
      visible={matchId !== null}
      transparent={false}
      animationType="fade"
      onRequestClose={onClose}
      accessibilityViewIsModal
    >
      <View
        style={[
          styles.root,
          { paddingTop: insets.top + spacing.xl, paddingBottom: insets.bottom + spacing.lg },
        ]}
        testID="match-moment"
      >
        <View style={styles.top}>
          <Logo variant="mark" size={spacing.xxxl + spacing.sm} tone="light" />
        </View>
        <View style={styles.center}>
          {unavailable ? (
            <AppText variant="h2" tone="onNight" style={styles.text}>
              Esta conexión ya no está disponible.
            </AppText>
          ) : !other ? (
            <LoadingState label="Preparando tu conexión…" />
          ) : (
            <>
              <View style={styles.photos}>
                <Animated.View
                  style={[styles.ring, styles.ringMine, leftStyle]}
                  testID="match-photo-mine"
                >
                  {myProfile ? (
                    <ProfilePhoto
                      profile={myProfile}
                      crop="head"
                      radius={radii.pill}
                      style={{ width: side, height: side }}
                    />
                  ) : (
                    <View style={[styles.placeholder, { width: side, height: side }]} />
                  )}
                </Animated.View>
                <Animated.View style={[styles.mark, markStyle]}>
                  <FlechazoMark size={spacing.huge + spacing.xl} tone="onNight" />
                </Animated.View>
                <Animated.View
                  style={[styles.ring, styles.ringOther, rightStyle]}
                  testID="match-photo-other"
                >
                  <ProfilePhoto
                    profile={other}
                    crop="head"
                    radius={radii.pill}
                    style={{ width: side, height: side }}
                  />
                </Animated.View>
              </View>
              <AppText variant="h1" tone="onNight" style={styles.text} accessibilityRole="header">
                ¡Habéis conectado!
              </AppText>
              <AppText variant="body" tone="onNight" style={styles.text}>
                Tú y {other.displayName} os habéis interesado el uno por el otro.
              </AppText>
              <AppText variant="caption" tone="onNight" style={styles.text}>
                La comunidad os vio encajar.
              </AppText>
            </>
          )}
        </View>
        <View style={styles.actions}>
          {matchId && !unavailable ? (
            <Button
              label="Ver conexión"
              variant="accent"
              size="lg"
              disabled={!other}
              onPress={() => onViewConnection(matchId)}
            />
          ) : null}
          <Button label="Seguir descubriendo" variant="secondary" onPress={onClose} />
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: colors.night,
    paddingHorizontal: spacing.xxl,
    width: '100%',
    maxWidth: CONTENT_MAX_WIDTH,
    alignSelf: 'center',
  },
  top: { alignItems: 'center' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: spacing.lg },
  photos: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center' },
  mark: { marginHorizontal: -spacing.xl, zIndex: 1 },
  // Verbena: anillos de color alrededor de las dos fotos sobre el fondo noche.
  ring: { borderRadius: radii.pill, borderWidth: strokes.bold + 1, padding: spacing.xxs },
  ringMine: { borderColor: colors.primary },
  ringOther: { borderColor: colors.lime },
  placeholder: { borderRadius: radii.pill, backgroundColor: colors.primarySoft },
  text: { textAlign: 'center' },
  actions: { gap: spacing.sm, width: '100%' },
});
