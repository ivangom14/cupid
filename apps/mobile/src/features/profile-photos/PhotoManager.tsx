import { useQuery } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { Modal, Platform, Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppText, Button, Card, Icon, IconButton, PhotoGallery, ProfilePhoto } from '@/components';
import { colors, CONTENT_MAX_WIDTH, MIN_TOUCH, PHOTO_ASPECT, radii, spacing } from '@/design';
import { useRepositories } from '@/data/DataSourceProvider';
import type { MyPhoto } from '@/domain';

import { addPhoto, canAdd, move, moveToPrimary, removeAt, replaceAt } from './photoOps';
import { photosAsProfile } from './photoProfile';
import {
  candidateToPhoto,
  photoErrorMessage,
  pickDevicePhoto,
  validateCandidate,
} from './photoSources';

export interface PhotoManagerProps {
  photos: MyPhoto[];
  /** Máximo de fotos (catálogo: `limits.photosMax`). */
  max: number;
  /** Nombre de pila para textos accesibles y la vista previa. */
  displayName?: string;
  onChange: (photos: MyPhoto[]) => void;
  testID?: string;
}

type Panel =
  | { kind: 'none' }
  | { kind: 'add'; replaceIndex: number | null; view: 'menu' | 'samples' }
  | { kind: 'actions'; index: number; confirming: boolean };

type Notice = { text: string; error: boolean } | null;

/**
 * Gestor de fotos del perfil (controlado). Todo se hace con botones (sin arrastrar), así que funciona
 * con lector de pantalla. Nada se sube ni se envía por red: las fotos se quedan en el dispositivo.
 */
export function PhotoManager({ photos, max, displayName, onChange, testID }: PhotoManagerProps) {
  const t = testID ?? 'photo-manager';
  const { me } = useRepositories();
  const [panel, setPanel] = useState<Panel>({ kind: 'none' });
  const [notice, setNotice] = useState<Notice>(null);
  const [viewing, setViewing] = useState<number | null>(null);
  const [picking, setPicking] = useState(false);

  const samples = useQuery({
    queryKey: ['me', 'sample-photos'],
    queryFn: () => me.listSamplePhotos(),
    staleTime: Infinity,
    enabled: panel.kind === 'add' && panel.view === 'samples',
  });

  const gallery = useMemo(() => photosAsProfile(photos, displayName), [photos, displayName]);
  const full = photos.length >= max;

  const say = (text: string, error = false) => setNotice({ text, error });
  const commit = (next: MyPhoto[], message: string) => {
    onChange(next);
    say(message);
  };

  const apply = (photo: MyPhoto) => {
    const replaceIndex = panel.kind === 'add' ? panel.replaceIndex : null;
    if (replaceIndex !== null) {
      const next = replaceAt(photos, replaceIndex, photo);
      if (next === photos) {
        say('Esa foto ya está en tu perfil.', true);
        return;
      }
      setPanel({ kind: 'none' });
      commit(next, `Foto ${replaceIndex + 1} sustituida.`);
      return;
    }
    if (!canAdd(photos, photo, max)) {
      say(
        photos.length >= max
          ? `Ya tienes ${max} fotos. Elimina alguna para añadir otra.`
          : 'Esa foto ya está en tu perfil.',
        true,
      );
      return;
    }
    const next = addPhoto(photos, photo, max);
    setPanel({ kind: 'none' });
    commit(next, `Foto añadida. Ahora tienes ${next.length} de ${max}.`);
  };

  const pickFromDevice = async () => {
    if (picking) return;
    setPicking(true);
    try {
      const result = await pickDevicePhoto();
      if (result.status === 'cancelled') return;
      const errors = validateCandidate(result.candidate);
      if (errors.length > 0) {
        say(photoErrorMessage(errors), true);
        return;
      }
      apply(candidateToPhoto(result.candidate));
    } catch {
      say('No se pudo abrir tus fotos. Inténtalo de nuevo.', true);
    } finally {
      setPicking(false);
    }
  };

  const openAdd = (replaceIndex: number | null) => {
    setNotice(null);
    setPanel({ kind: 'add', replaceIndex, view: 'menu' });
  };

  const act = (index: number) => {
    setNotice(null);
    setPanel({ kind: 'actions', index, confirming: false });
  };

  const renderThumb = (photo: MyPhoto, index: number) => (
    <Pressable
      key={photo.id}
      accessibilityRole="button"
      accessibilityLabel={`Foto ${index + 1} de ${photos.length}${index === 0 ? ', principal' : ''}`}
      accessibilityHint="Abre las acciones de esta foto"
      onPress={() => act(index)}
      style={styles.cell}
      testID={`${t}-slot-${index}`}
    >
      <ProfilePhoto
        profile={photosAsProfile([photo], displayName)}
        crop="head"
        radius={radii.md}
        style={StyleSheet.absoluteFill}
      />
      {index === 0 ? (
        <View style={styles.badge} pointerEvents="none">
          <AppText variant="overline" tone="onPrimary">
            Principal
          </AppText>
        </View>
      ) : null}
    </Pressable>
  );

  const renderEmpty = (index: number) => (
    <Pressable
      key={`empty-${index}`}
      accessibilityRole="button"
      accessibilityLabel={`Hueco libre ${index + 1}: añadir foto`}
      onPress={() => openAdd(null)}
      style={[styles.cell, styles.empty]}
      testID={`${t}-slot-${index}`}
    >
      <Icon name="camera-outline" size={24} color={colors.inkMuted} />
      {index === 0 ? (
        <AppText variant="overline" tone="muted">
          Principal
        </AppText>
      ) : null}
    </Pressable>
  );

  const slots = Array.from({ length: max }, (_, i) => {
    const photo = photos[i];
    return photo ? renderThumb(photo, i) : renderEmpty(i);
  });

  const closeBtn = (
    <Button
      label="Cerrar"
      variant="ghost"
      onPress={() => setPanel({ kind: 'none' })}
      testID={`${t}-panel-close`}
    />
  );

  return (
    <View style={styles.root} testID={t}>
      <View style={styles.titleRow}>
        <AppText variant="bodyStrong" testID={`${t}-count`}>
          {photos.length} de {max}
        </AppText>
        <AppText variant="caption" tone="muted">
          La primera es tu foto principal
        </AppText>
      </View>
      <View style={styles.grid}>{slots}</View>

      {notice ? (
        <AppText
          variant="caption"
          tone={notice.error ? 'accent' : 'muted'}
          accessibilityRole={notice.error ? 'alert' : undefined}
          accessibilityLiveRegion="polite"
          testID={`${t}-notice`}
        >
          {notice.text}
        </AppText>
      ) : null}

      {panel.kind === 'add' ? (
        <Card style={styles.panel} testID={`${t}-add-sheet`}>
          {panel.view === 'menu' ? (
            <>
              <AppText variant="title" accessibilityRole="header">
                {panel.replaceIndex !== null ? 'Sustituir foto' : 'Añadir foto'}
              </AppText>
              <Button
                label="Fotos de prueba (ficticias)"
                icon="images-outline"
                variant="soft"
                onPress={() => setPanel({ ...panel, view: 'samples' })}
                testID={`${t}-source-samples`}
              />
              <Button
                label="Desde tu dispositivo"
                icon="camera-outline"
                variant="soft"
                loading={picking}
                onPress={() => void pickFromDevice()}
                testID={`${t}-source-device`}
              />
              {closeBtn}
            </>
          ) : (
            <>
              <AppText variant="title" accessibilityRole="header">
                Fotos de prueba (ficticias)
              </AppText>
              <AppText variant="caption" tone="muted">
                Son imágenes de demostración, no de personas reales.
              </AppText>
              {samples.isPending ? (
                <AppText variant="caption" tone="muted" accessibilityRole="progressbar">
                  Cargando fotos…
                </AppText>
              ) : samples.isError ? (
                <AppText variant="caption" tone="accent" accessibilityRole="alert">
                  No se pudieron cargar las fotos de prueba.
                </AppText>
              ) : (
                <View style={styles.grid} testID={`${t}-samples`}>
                  {samples.data.map((sample, i) => {
                    const added = photos.some(
                      (p) =>
                        p.id === sample.id ||
                        (p.ref.kind === 'sample' &&
                          sample.ref.kind === 'sample' &&
                          p.ref.key === sample.ref.key),
                    );
                    return (
                      <Pressable
                        key={sample.id}
                        accessibilityRole="button"
                        accessibilityLabel={`Foto de prueba ${i + 1}, ficticia${added ? ', ya añadida' : ''}`}
                        accessibilityState={{ disabled: added }}
                        disabled={added}
                        onPress={() => apply(sample)}
                        style={styles.cell}
                        testID={`${t}-sample-${i}`}
                      >
                        <ProfilePhoto
                          profile={photosAsProfile([sample])}
                          crop="head"
                          radius={radii.md}
                          style={StyleSheet.absoluteFill}
                        />
                        {added ? (
                          <View style={styles.dim} pointerEvents="none">
                            <Icon name="checkmark-circle" size={28} color={colors.onPrimary} />
                          </View>
                        ) : null}
                      </Pressable>
                    );
                  })}
                </View>
              )}
              <Button
                label="Volver"
                variant="ghost"
                onPress={() => setPanel({ ...panel, view: 'menu' })}
                testID={`${t}-samples-back`}
              />
            </>
          )}
        </Card>
      ) : null}

      {panel.kind === 'actions' && photos[panel.index] ? (
        <Card style={styles.panel} testID={`${t}-actions`}>
          <AppText variant="title" accessibilityRole="header">
            Foto {panel.index + 1} de {photos.length}
            {panel.index === 0 ? ' (principal)' : ''}
          </AppText>
          {panel.confirming ? (
            <>
              <AppText variant="body" accessibilityRole="alert">
                ¿Eliminar esta foto de tu perfil?
              </AppText>
              <View style={styles.row}>
                <Button
                  label="Cancelar"
                  variant="secondary"
                  style={styles.flex}
                  onPress={() => setPanel({ ...panel, confirming: false })}
                  testID={`${t}-delete-cancel`}
                />
                <Button
                  label="Sí, eliminar"
                  style={styles.flex}
                  onPress={() => {
                    const next = removeAt(photos, panel.index);
                    setPanel({ kind: 'none' });
                    commit(next, `Foto eliminada. Ahora tienes ${next.length} de ${max}.`);
                  }}
                  testID={`${t}-delete-confirm`}
                />
              </View>
            </>
          ) : (
            <>
              <Button
                label="Ver"
                icon="eye-outline"
                variant="soft"
                onPress={() => setViewing(panel.index)}
                testID={`${t}-action-view`}
              />
              {panel.index > 0 ? (
                <Button
                  label="Hacer principal"
                  variant="soft"
                  onPress={() => {
                    commit(moveToPrimary(photos, panel.index), 'Ahora es tu foto principal.');
                    setPanel({ kind: 'actions', index: 0, confirming: false });
                  }}
                  testID={`${t}-action-primary`}
                />
              ) : null}
              {panel.index > 0 ? (
                <Button
                  label="Mover antes"
                  icon="arrow-back"
                  variant="soft"
                  onPress={() => {
                    const index = panel.index - 1;
                    commit(
                      move(photos, panel.index, -1),
                      `Foto movida a la posición ${index + 1}.`,
                    );
                    setPanel({ kind: 'actions', index, confirming: false });
                  }}
                  testID={`${t}-action-before`}
                />
              ) : null}
              {panel.index < photos.length - 1 ? (
                <Button
                  label="Mover después"
                  icon="arrow-forward"
                  variant="soft"
                  onPress={() => {
                    const index = panel.index + 1;
                    commit(move(photos, panel.index, 1), `Foto movida a la posición ${index + 1}.`);
                    setPanel({ kind: 'actions', index, confirming: false });
                  }}
                  testID={`${t}-action-after`}
                />
              ) : null}
              <Button
                label="Sustituir"
                icon="swap-horizontal"
                variant="soft"
                onPress={() => openAdd(panel.index)}
                testID={`${t}-action-replace`}
              />
              <Button
                label="Eliminar"
                icon="trash-outline"
                variant="secondary"
                onPress={() => setPanel({ ...panel, confirming: true })}
                testID={`${t}-action-delete`}
              />
              {closeBtn}
            </>
          )}
        </Card>
      ) : null}

      {panel.kind === 'none' ? (
        <Button
          label="Añadir foto"
          icon="camera-outline"
          variant="soft"
          disabled={full}
          onPress={() => openAdd(null)}
          testID={`${t}-add`}
        />
      ) : null}
      {full && panel.kind === 'none' ? (
        <AppText variant="caption" tone="muted">
          Has llegado al máximo de {max} fotos.
        </AppText>
      ) : null}
      <AppText variant="caption" tone="subtle" testID={`${t}-privacy`}>
        Tus fotos se quedan en este dispositivo (demo)
      </AppText>
      {Platform.OS === 'web' ? (
        // Limitación documentada (fase 2): en la web el selector entrega una URL `blob:` que solo
        // vive mientras la página está abierta; conservarla exigiría almacenamiento que es de la Fase 4.
        <AppText variant="caption" tone="subtle" testID={`${t}-web-note`}>
          En la versión web, las fotos de tu dispositivo se pierden al recargar la página. Las fotos
          de prueba sí se conservan.
        </AppText>
      ) : null}

      <PhotoViewer
        visible={viewing !== null && !!photos[viewing]}
        profile={gallery}
        start={viewing ?? 0}
        onClose={() => setViewing(null)}
        testID={`${t}-viewer`}
      />
    </View>
  );
}

function PhotoViewer({
  visible,
  profile,
  start,
  onClose,
  testID,
}: {
  visible: boolean;
  profile: ReturnType<typeof photosAsProfile>;
  start: number;
  onClose: () => void;
  testID: string;
}) {
  const insets = useSafeAreaInsets();
  const [index, setIndex] = useState(start);
  return (
    <Modal
      visible={visible}
      animationType="fade"
      onRequestClose={onClose}
      onShow={() => setIndex(start)}
      statusBarTranslucent
      accessibilityViewIsModal
    >
      {visible ? (
        <View style={[styles.viewer, { paddingTop: insets.top + spacing.md }]} testID={testID}>
          <View style={styles.viewerBar}>
            <IconButton
              icon="close"
              label="Cerrar foto"
              size="sm"
              onPress={onClose}
              testID={`${testID}-close`}
            />
          </View>
          <View style={styles.viewerBody}>
            <PhotoGallery
              profile={profile}
              index={Math.min(index, Math.max(0, profile.photos.length - 1))}
              onIndexChange={setIndex}
              radius={radii.lg}
              style={styles.viewerGallery}
              testID={`${testID}-gallery`}
            />
          </View>
        </View>
      ) : null}
    </Modal>
  );
}

const styles = StyleSheet.create({
  root: { gap: spacing.md },
  flex: { flex: 1 },
  row: { flexDirection: 'row', gap: spacing.sm },
  titleRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between' },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  cell: {
    width: '31%',
    aspectRatio: PHOTO_ASPECT,
    minHeight: MIN_TOUCH,
    borderRadius: radii.md,
    overflow: 'hidden',
    backgroundColor: colors.backgroundAlt,
  },
  empty: {
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.xs,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: colors.primaryLine,
  },
  badge: {
    position: 'absolute',
    left: spacing.xs,
    bottom: spacing.xs,
    backgroundColor: colors.primary,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xxs,
    borderRadius: radii.pill,
  },
  dim: {
    ...StyleSheet.absoluteFill,
    backgroundColor: colors.overlay,
    alignItems: 'center',
    justifyContent: 'center',
  },
  panel: { gap: spacing.sm },
  viewer: { flex: 1, backgroundColor: colors.night },
  viewerBar: { paddingHorizontal: spacing.lg, alignItems: 'flex-end' },
  viewerBody: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: spacing.lg },
  viewerGallery: { width: '100%', maxWidth: CONTENT_MAX_WIDTH, aspectRatio: PHOTO_ASPECT },
});
