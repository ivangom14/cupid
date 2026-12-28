import { useQuery } from '@tanstack/react-query';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Modal, Platform, Pressable, StyleSheet, View } from 'react-native';
import type { LayoutChangeEvent, ViewStyle } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppText, Button, IconButton, Icon, PhotoGallery, ProfilePhoto } from '@/components';
import { colors, CONTENT_MAX_WIDTH, MIN_TOUCH, PHOTO_ASPECT, radii, spacing } from '@/design';
import { useRepositories } from '@/data/DataSourceProvider';
import { PROFILE_LIMITS, defaultCrop } from '@/domain/profile';
import type { MyPhoto, PhotoCrop } from '@/domain';

import { PhotoCropEditor } from './PhotoCropEditor';
import {
  newClientUploadId,
  uploadFailureMessage,
  usePhotoMutations,
  useUploadQueue,
  failureOf,
  type UploadItem,
} from './hooks';
import { addPhoto, canAdd, move, moveToPrimary, removeAt, replaceAt } from './photoOps';
import { photosAsProfile } from './photoProfile';
import {
  candidateToPhoto,
  isDemoPhotoSourceEnabled,
  photoPickMessage,
  pickDevicePhoto,
  validateCandidate,
  type DevicePickSource,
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

/** Hoja/menú modal único (evita apilar modales, que en iOS no se presentan bien). */
type Overlay =
  | { view: 'menu'; index: number; confirming: boolean }
  | { view: 'source'; replaceIndex: number | null; denied: boolean }
  | { view: 'samples'; replaceIndex: number | null };

/** Foto recién elegida pendiente de encuadrar (nueva o que sustituye a `replaceIndex`) o ajuste de una existente. */
type Editing =
  { kind: 'new'; photo: MyPhoto; replaceIndex: number | null } | { kind: 'adjust'; index: number };

type Notice = { text: string; error: boolean } | null;

/** En iOS el selector nativo no se presenta mientras otro modal se está cerrando. */
const NATIVE_PICKER_DELAY_MS = Platform.OS === 'ios' ? 350 : 0;
const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * Gestor de fotos del perfil (controlado): rejilla de tarjetas 4:5. La tarjeta vacía abre directamente
 * el selector (web: el del navegador; nativo: hoja «Fototeca» / «Hacer foto»). Todo se puede hacer con
 * botones (sin arrastrar), así que funciona con lector de pantalla. Nada se sube: las fotos se quedan
 * en el dispositivo y el encuadre se guarda como metadato (la imagen original no se modifica).
 */
export function PhotoManager({ photos, max, displayName, onChange, testID }: PhotoManagerProps) {
  const t = testID ?? 'photo-manager';
  const { me } = useRepositories();
  // Cuentas (Fase 4): cada operación se confirma en el servidor antes de mostrarse. Demo: local.
  const server = me.source === 'api';
  const demo = !server && isDemoPhotoSourceEnabled();
  const mutations = usePhotoMutations();
  const photosRef = useRef(photos);
  useEffect(() => {
    photosRef.current = photos;
  });
  const [busy, setBusy] = useState(false);
  const queue = useUploadQueue({ onUploaded: (photo, item) => handleUploaded(photo, item) });
  const newUploads = queue.items.filter((i) => !i.input.replacesPhotoId);
  const maxMb = Math.round(PROFILE_LIMITS.photoMaxBytes / (1024 * 1024));
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [viewing, setViewing] = useState<number | null>(null);
  const grid = useGridCell();
  const sampleGrid = useGridCell();
  const [picking, setPicking] = useState(false);

  const samples = useQuery({
    queryKey: ['me', 'sample-photos'],
    queryFn: () => me.listSamplePhotos(),
    staleTime: Infinity,
    enabled: demo && overlay?.view === 'samples',
  });

  const gallery = useMemo(() => photosAsProfile(photos, displayName), [photos, displayName]);
  const full = photos.length + newUploads.length >= max;

  const say = (text: string, error = false) => setNotice({ text, error });
  const commit = (next: MyPhoto[], message: string) => {
    onChange(next);
    say(message);
  };

  /** Añade o sustituye (según `replaceIndex`) la foto ya encuadrada. */
  const apply = (photo: MyPhoto, replaceIndex: number | null) => {
    if (server) {
      startUpload(photo, replaceIndex);
      return;
    }
    if (replaceIndex !== null) {
      const next = replaceAt(photos, replaceIndex, photo);
      if (next === photos) {
        say('Esa foto ya está en tu perfil.', true);
        return;
      }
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
    commit(next, `Foto añadida. Ahora tienes ${next.length} de ${max}.`);
  };

  /** Cuentas: inicia la subida (la foto solo entra en la lista cuando el servidor la confirma). */
  const startUpload = (photo: MyPhoto, replaceIndex: number | null) => {
    const replaced = replaceIndex !== null ? photos[replaceIndex] : undefined;
    if (replaceIndex !== null && !replaced) return;
    if (replaceIndex === null && photos.length + newUploads.length >= max) {
      say(`Ya tienes ${max} fotos. Elimina alguna para añadir otra.`, true);
      return;
    }
    if (photo.ref.kind !== 'device') return;
    const clientUploadId = newClientUploadId();
    setNotice(null);
    queue.start({
      key: clientUploadId,
      preview: photo,
      input: {
        clientUploadId,
        uri: photo.ref.uri,
        mimeType: photo.mimeType,
        byteSize: photo.byteSize,
        width: photo.width,
        height: photo.height,
        crop: photo.crop ?? null,
        replacesPhotoId: replaced?.id ?? null,
      },
    });
  };

  /** Subida confirmada: la lista pasa a ser la del servidor (con aviso si no guardó el encuadre). */
  async function handleUploaded(photo: MyPhoto, item: UploadItem) {
    const apply = (list: MyPhoto[]) => onChange(list);
    const current = photosRef.current;
    await me
      .listPhotos()
      .then(apply, () =>
        apply(
          item.input.replacesPhotoId
            ? current.map((p) => (p.id === item.input.replacesPhotoId ? photo : p))
            : [...current.filter((p) => p.id !== photo.id), photo],
        ),
      );
    if (item.input.crop && !photo.crop) {
      say(
        'Foto añadida, pero no hemos podido guardar el encuadre. Revísalo en «Ajustar encuadre».',
      );
    } else {
      say(item.input.replacesPhotoId ? 'Foto sustituida.' : 'Foto añadida.');
    }
  }

  /** Cuentas: ejecuta una operación en el servidor y cambia la lista solo con su respuesta. */
  const serverOp = async <T,>(work: () => Promise<T>, done: (result: T) => void, ok: string) => {
    if (busy) return;
    setBusy(true);
    try {
      const result = await work();
      done(result);
      say(ok);
    } catch (error) {
      say(uploadFailureMessage(failureOf(error), maxMb), true);
    } finally {
      setBusy(false);
    }
  };

  /** Valida lo elegido y abre el editor de encuadre: la foto solo se añade al guardar. */
  const pick = async (source: DevicePickSource, replaceIndex: number | null) => {
    if (picking) return;
    setPicking(true);
    try {
      // Sin `await` antes: en web el selector debe abrirse dentro del gesto del usuario.
      const result = await pickDevicePhoto(source);
      if (result.status === 'cancelled') return;
      if (result.status === 'denied') {
        setOverlay({ view: 'source', replaceIndex, denied: true });
        return;
      }
      const errors = validateCandidate(result.candidate);
      if (errors.length > 0) {
        say(photoPickMessage(result.candidate, errors), true);
        return;
      }
      const photo = candidateToPhoto(result.candidate);
      if (server) {
        if (replaceIndex === null && photos.length + newUploads.length >= max) {
          say(`Ya tienes ${max} fotos. Elimina alguna para añadir otra.`, true);
          return;
        }
        setEditing({ kind: 'new', photo, replaceIndex });
        return;
      }
      const duplicate =
        replaceIndex !== null
          ? replaceAt(photos, replaceIndex, photo) === photos
          : !canAdd(photos, photo, max);
      if (duplicate) {
        apply(photo, replaceIndex); // informa del motivo (duplicada o límite)
        return;
      }
      setEditing({ kind: 'new', photo, replaceIndex });
    } catch {
      say('No se pudo abrir tus fotos. Inténtalo de nuevo.', true);
    } finally {
      setPicking(false);
    }
  };

  /** Pulsación en una tarjeta vacía o «Sustituir»: abre el selector directamente. */
  const openPicker = (replaceIndex: number | null) => {
    setNotice(null);
    setOverlay(null);
    if (Platform.OS === 'web') {
      void pick('library', replaceIndex);
      return;
    }
    setOverlay({ view: 'source', replaceIndex, denied: false });
  };

  const pickNative = async (source: DevicePickSource, replaceIndex: number | null) => {
    setOverlay(null);
    if (NATIVE_PICKER_DELAY_MS > 0) await wait(NATIVE_PICKER_DELAY_MS);
    await pick(source, replaceIndex);
  };

  const saveCrop = (crop: PhotoCrop) => {
    const current = editing;
    setEditing(null);
    if (!current) return;
    if (current.kind === 'new') {
      apply({ ...current.photo, crop }, current.replaceIndex);
      return;
    }
    const target = photos[current.index];
    if (!target) return;
    if (server) {
      void serverOp(
        () => mutations.crop.mutateAsync({ id: target.id, crop }),
        (saved) => onChange(photos.map((p) => (p.id === saved.id ? saved : p))),
        'Encuadre actualizado.',
      );
      return;
    }
    commit(
      photos.map((p, i) => (i === current.index ? { ...p, crop } : p)),
      'Encuadre actualizado.',
    );
  };

  const addSample = (sample: MyPhoto, replaceIndex: number | null) => {
    setOverlay(null);
    apply(
      { ...sample, crop: sample.crop ?? defaultCrop(sample.width, sample.height, sample.focus) },
      replaceIndex,
    );
  };

  /** Primera = principal. Cuentas: el orden lo confirma el servidor. */
  const reorderTo = (next: MyPhoto[], message: string) => {
    if (next === photos) return;
    if (!server) {
      commit(next, message);
      return;
    }
    void serverOp(
      () => mutations.reorder.mutateAsync(next.map((p) => p.id)),
      (list) => onChange(list),
      message,
    );
  };

  const editorPhoto =
    editing?.kind === 'new' ? editing.photo : editing ? photos[editing.index] : undefined;

  const renderThumb = (photo: MyPhoto, index: number) => (
    <View key={photo.id} style={[styles.cell, grid.cell]}>
      {renderReplacing(photo.id, index)}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Foto ${index + 1} de ${photos.length}${index === 0 ? ', principal' : ''}. Ver fotografía`}
        onPress={() => setViewing(index)}
        style={StyleSheet.absoluteFill}
        testID={`${t}-slot-${index}`}
      >
        <ProfilePhoto
          profile={photosAsProfile([photo], displayName)}
          crop="full"
          radius={radii.md}
          style={StyleSheet.absoluteFill}
        />
      </Pressable>
      {HIDDEN_LABELS[photo.moderationStatus] ? (
        <View style={styles.hiddenBadge} pointerEvents="none" testID={`${t}-hidden-${index}`}>
          <AppText variant="overline" tone="onStrong">
            {HIDDEN_LABELS[photo.moderationStatus]}
          </AppText>
        </View>
      ) : null}
      {index === 0 ? (
        <View style={styles.badge} pointerEvents="none">
          <AppText variant="overline" tone="onPrimary">
            Principal
          </AppText>
        </View>
      ) : null}
      <View style={styles.more}>
        <IconButton
          icon="ellipsis-horizontal"
          label={`Opciones de la foto ${index + 1}`}
          size="xs"
          onPress={() => {
            setNotice(null);
            setOverlay({ view: 'menu', index, confirming: false });
          }}
          testID={`${t}-more-${index}`}
        />
      </View>
    </View>
  );

  /** Estado de la subida: «Subiendo… N %», «Procesando…» o error con reintento y descarte. */
  const uploadOverlay = (item: UploadItem, index: number) => (
    <View style={styles.dim} testID={`${t}-upload-${index}`}>
      {item.status === 'error' ? (
        <>
          <AppText variant="caption" tone="onStrong" testID={`${t}-upload-status-${index}`}>
            Error al subir
          </AppText>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Reintentar la subida"
            onPress={() => queue.retry(item.key)}
            style={styles.uploadAction}
            testID={`${t}-upload-retry-${index}`}
          >
            <AppText variant="label" tone="onStrong">
              Reintentar
            </AppText>
          </Pressable>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Descartar la subida"
            onPress={() => queue.discard(item.key)}
            style={styles.uploadAction}
            testID={`${t}-upload-discard-${index}`}
          >
            <AppText variant="label" tone="onStrong">
              Descartar
            </AppText>
          </Pressable>
        </>
      ) : (
        <>
          <AppText
            variant="caption"
            tone="onStrong"
            accessibilityRole="progressbar"
            accessibilityLiveRegion="polite"
            testID={`${t}-upload-status-${index}`}
          >
            {item.phase === 'processing'
              ? 'Procesando…'
              : item.progress !== null
                ? `Subiendo… ${Math.round(item.progress * 100)} %`
                : 'Subiendo…'}
          </AppText>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Cancelar la subida"
            onPress={() => queue.cancel(item.key)}
            style={styles.uploadAction}
            testID={`${t}-upload-cancel-${index}`}
          >
            <AppText variant="label" tone="onStrong">
              Cancelar
            </AppText>
          </Pressable>
        </>
      )}
    </View>
  );

  /** Tarjeta de una foto nueva que se está subiendo (aún no está en la lista del servidor). */
  const renderUpload = (item: UploadItem, index: number) => (
    <View key={item.key} style={[styles.cell, grid.cell]}>
      <ProfilePhoto
        profile={photosAsProfile([item.preview], displayName)}
        crop="full"
        radius={radii.md}
        style={StyleSheet.absoluteFill}
      />
      {uploadOverlay(item, index)}
    </View>
  );

  /** Sustitución en curso: la tarjeta de la foto actual muestra el estado (la anterior se conserva). */
  const renderReplacing = (photoId: string, index: number) => {
    const item = queue.items.find((i) => i.input.replacesPhotoId === photoId);
    return item ? uploadOverlay(item, index) : null;
  };

  const renderEmpty = (index: number) => (
    <Pressable
      key={`empty-${index}`}
      accessibilityRole="button"
      accessibilityLabel={`Hueco libre ${index + 1}: añadir foto`}
      onPress={() => openPicker(null)}
      style={[styles.cell, grid.cell, styles.empty]}
      testID={`${t}-slot-${index}`}
    >
      <AppText variant="title" tone="muted" accessibilityElementsHidden>
        +
      </AppText>
      <AppText variant="caption" tone="muted">
        Añadir
      </AppText>
    </Pressable>
  );

  const slots = Array.from({ length: max }, (_, i) => {
    const photo = photos[i];
    if (photo) return renderThumb(photo, i);
    const upload = newUploads[i - photos.length];
    return upload ? renderUpload(upload, i) : renderEmpty(i);
  });
  const failed = queue.items.find((i) => i.status === 'error');
  const hiddenCount = photos.filter((p) => HIDDEN_LABELS[p.moderationStatus] !== undefined).length;

  const closeOverlay = () => setOverlay(null);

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
      <View style={styles.grid} onLayout={grid.onLayout} testID={`${t}-grid`}>
        {slots}
      </View>
      {hiddenCount > 0 ? (
        <AppText
          variant="caption"
          tone="accent"
          accessibilityRole="alert"
          testID={`${t}-hidden-notice`}
        >
          {hiddenCount === 1
            ? 'Una de tus fotos no se muestra a otras personas ahora mismo.'
            : `${hiddenCount} de tus fotos no se muestran a otras personas ahora mismo.`}{' '}
          Puedes cambiarla o eliminarla; en el Centro de seguridad (Perfil) ves tus medidas.
        </AppText>
      ) : null}

      {demo && !full ? (
        <Pressable
          accessibilityRole="link"
          accessibilityLabel="Usar fotos de prueba (demo)"
          onPress={() => setOverlay({ view: 'samples', replaceIndex: null })}
          hitSlop={8}
          style={styles.demoLink}
          testID={`${t}-demo-samples`}
        >
          <AppText variant="caption" tone="muted" style={styles.underline}>
            Usar fotos de prueba (demo)
          </AppText>
        </Pressable>
      ) : null}

      {failed ? (
        <AppText
          variant="caption"
          tone="accent"
          accessibilityRole="alert"
          testID={`${t}-upload-error`}
        >
          {uploadFailureMessage(failed.error ?? 'other', maxMb)}
        </AppText>
      ) : null}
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

      {full ? (
        <AppText variant="caption" tone="muted">
          Has llegado al máximo de {max} fotos.
        </AppText>
      ) : null}
      <AppText variant="caption" tone="subtle" testID={`${t}-privacy`}>
        {server
          ? 'Tus fotos se guardan de forma privada en tu cuenta.'
          : 'Tus fotos se quedan en este dispositivo (demo)'}
      </AppText>
      {!server && Platform.OS === 'web' ? (
        // Limitación documentada (fase 2): en la web el selector entrega una URL `blob:` que solo
        // vive mientras la página está abierta; conservarla exigiría almacenamiento que es de la Fase 4.
        <AppText variant="caption" tone="subtle" testID={`${t}-web-note`}>
          En la versión web, las fotos de tu dispositivo se pierden al recargar la página. Las fotos
          de prueba sí se conservan.
        </AppText>
      ) : null}

      <Modal
        visible={overlay !== null}
        transparent
        animationType="fade"
        onRequestClose={closeOverlay}
        statusBarTranslucent
        accessibilityViewIsModal
      >
        {overlay ? (
          <View style={styles.backdrop}>
            <Pressable
              style={StyleSheet.absoluteFill}
              onPress={closeOverlay}
              accessibilityRole="button"
              accessibilityLabel="Cerrar"
              testID={`${t}-overlay-backdrop`}
            />
            <View style={styles.sheet} testID={`${t}-overlay`}>
              {overlay.view === 'menu' && photos[overlay.index] ? (
                <MenuContent
                  t={t}
                  index={overlay.index}
                  total={photos.length}
                  confirming={overlay.confirming}
                  onView={() => {
                    setOverlay(null);
                    setViewing(overlay.index);
                  }}
                  onAdjust={() => {
                    setOverlay(null);
                    setEditing({ kind: 'adjust', index: overlay.index });
                  }}
                  onPrimary={() => {
                    setOverlay(null);
                    reorderTo(moveToPrimary(photos, overlay.index), 'Ahora es tu foto principal.');
                  }}
                  onMove={(delta) => {
                    setOverlay(null);
                    reorderTo(
                      move(photos, overlay.index, delta),
                      `Foto movida a la posición ${overlay.index + delta + 1}.`,
                    );
                  }}
                  onReplace={() => openPicker(overlay.index)}
                  onAskDelete={() => setOverlay({ ...overlay, confirming: true })}
                  onCancelDelete={() => setOverlay({ ...overlay, confirming: false })}
                  onDelete={() => {
                    const next = removeAt(photos, overlay.index);
                    const target = photos[overlay.index];
                    setOverlay(null);
                    if (server && target) {
                      void serverOp(
                        () => mutations.remove.mutateAsync(target.id),
                        () => onChange(next),
                        `Foto eliminada. Ahora tienes ${next.length} de ${max}.`,
                      );
                      return;
                    }
                    commit(next, `Foto eliminada. Ahora tienes ${next.length} de ${max}.`);
                  }}
                  onClose={closeOverlay}
                />
              ) : null}
              {overlay.view === 'source' ? (
                <>
                  <AppText variant="title" accessibilityRole="header">
                    {overlay.replaceIndex !== null ? 'Sustituir foto' : 'Añadir foto'}
                  </AppText>
                  {overlay.denied ? (
                    <AppText variant="caption" tone="accent" accessibilityRole="alert">
                      No tenemos permiso para usar la cámara. Puedes activarlo en los ajustes del
                      dispositivo o elegir una foto de la fototeca.
                    </AppText>
                  ) : null}
                  <Button
                    label="Fototeca"
                    icon="images-outline"
                    variant="soft"
                    onPress={() => void pickNative('library', overlay.replaceIndex)}
                    testID={`${t}-source-library`}
                  />
                  <Button
                    label="Hacer foto"
                    icon="camera-outline"
                    variant="soft"
                    onPress={() => void pickNative('camera', overlay.replaceIndex)}
                    testID={`${t}-source-camera`}
                  />
                  {demo ? (
                    <Button
                      label="Fotos de prueba (demo)"
                      variant="ghost"
                      onPress={() =>
                        setOverlay({ view: 'samples', replaceIndex: overlay.replaceIndex })
                      }
                      testID={`${t}-source-samples`}
                    />
                  ) : null}
                  <Button
                    label="Cancelar"
                    variant="ghost"
                    onPress={closeOverlay}
                    testID={`${t}-overlay-close`}
                  />
                </>
              ) : null}
              {overlay.view === 'samples' && demo ? (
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
                    <View
                      style={styles.grid}
                      onLayout={sampleGrid.onLayout}
                      testID={`${t}-samples`}
                    >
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
                            aria-disabled={added}
                            disabled={added || (full && overlay.replaceIndex === null)}
                            onPress={() => addSample(sample, overlay.replaceIndex)}
                            style={[styles.cell, sampleGrid.cell]}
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
                                <Icon name="checkmark-circle" size={28} color={colors.onStrong} />
                              </View>
                            ) : null}
                          </Pressable>
                        );
                      })}
                    </View>
                  )}
                  <Button
                    label="Cerrar"
                    variant="ghost"
                    onPress={closeOverlay}
                    testID={`${t}-samples-close`}
                  />
                </>
              ) : null}
            </View>
          </View>
        ) : null}
      </Modal>

      {editorPhoto ? (
        <PhotoCropEditor
          visible={editing !== null}
          image={{
            source: editorPhoto.source,
            width: editorPhoto.width,
            height: editorPhoto.height,
          }}
          initialCrop={editing?.kind === 'adjust' ? editorPhoto.crop : undefined}
          focus={editorPhoto.focus}
          onCancel={() => setEditing(null)}
          onSave={saveCrop}
        />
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

interface MenuProps {
  t: string;
  index: number;
  total: number;
  confirming: boolean;
  onView: () => void;
  onAdjust: () => void;
  onPrimary: () => void;
  onMove: (delta: -1 | 1) => void;
  onReplace: () => void;
  onAskDelete: () => void;
  onCancelDelete: () => void;
  onDelete: () => void;
  onClose: () => void;
}

function MenuContent(p: MenuProps) {
  const { t, index, total } = p;
  return (
    <View testID={`${t}-actions`} style={styles.menu}>
      <AppText variant="title" accessibilityRole="header">
        Foto {index + 1} de {total}
        {index === 0 ? ' (principal)' : ''}
      </AppText>
      {p.confirming ? (
        <>
          <AppText variant="body" accessibilityRole="alert">
            ¿Eliminar esta foto de tu perfil?
          </AppText>
          <View style={styles.row}>
            <Button
              label="Cancelar"
              variant="secondary"
              style={styles.flex}
              onPress={p.onCancelDelete}
              testID={`${t}-delete-cancel`}
            />
            <Button
              label="Sí, eliminar"
              style={styles.flex}
              onPress={p.onDelete}
              testID={`${t}-delete-confirm`}
            />
          </View>
        </>
      ) : (
        <>
          <MenuRow label="Ver fotografía" onPress={p.onView} testID={`${t}-action-view`} />
          <MenuRow label="Ajustar encuadre" onPress={p.onAdjust} testID={`${t}-action-adjust`} />
          {index > 0 ? (
            <MenuRow
              label="Establecer como principal"
              onPress={p.onPrimary}
              testID={`${t}-action-primary`}
            />
          ) : null}
          {index > 0 ? (
            <MenuRow
              label="Mover antes"
              onPress={() => p.onMove(-1)}
              testID={`${t}-action-before`}
            />
          ) : null}
          {index < total - 1 ? (
            <MenuRow
              label="Mover después"
              onPress={() => p.onMove(1)}
              testID={`${t}-action-after`}
            />
          ) : null}
          <MenuRow label="Sustituir" onPress={p.onReplace} testID={`${t}-action-replace`} />
          <MenuRow label="Eliminar" danger onPress={p.onAskDelete} testID={`${t}-action-delete`} />
          <Button label="Cerrar" variant="ghost" onPress={p.onClose} testID={`${t}-panel-close`} />
        </>
      )}
    </View>
  );
}

function MenuRow({
  label,
  onPress,
  danger,
  testID,
}: {
  label: string;
  onPress: () => void;
  danger?: boolean;
  testID: string;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={({ pressed }) => [styles.menuRow, pressed && styles.menuRowPressed]}
      testID={testID}
    >
      <AppText variant="body" tone={danger ? 'accent' : 'default'}>
        {label}
      </AppText>
    </Pressable>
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

/** Fotos propias que otras personas no ven (Fase 8): etiqueta corta sobre la miniatura. */
const HIDDEN_LABELS: Partial<Record<string, string>> = {
  rejected: 'No visible',
  restricted: 'Restringida',
  removed: 'Retirada',
  needs_review: 'En revisión',
};

/** Columnas de la rejilla de fotos. */
const GRID_COLUMNS = 3;

/**
 * Tamaño explícito de cada celda (proporción 4:5) a partir del ancho medido de la rejilla.
 * En iOS/Android, `width: '%'` + `aspectRatio` dentro de una fila con salto de línea no
 * respeta la proporción y la celda queda achatada a su altura mínima.
 */
function useGridCell(): { onLayout: (e: LayoutChangeEvent) => void; cell: ViewStyle | null } {
  const [width, setWidth] = useState(0);
  const onLayout = (e: LayoutChangeEvent) => {
    const next = Math.floor(e.nativeEvent.layout.width);
    setWidth((prev) => (prev === next ? prev : next));
  };
  const cell = useMemo<ViewStyle | null>(() => {
    if (width <= 0) return null;
    const size = Math.floor((width - spacing.sm * (GRID_COLUMNS - 1)) / GRID_COLUMNS);
    return { width: size, height: Math.round(size / PHOTO_ASPECT) };
  }, [width]);
  return { onLayout, cell };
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
  more: { position: 'absolute', top: spacing.xxs, right: spacing.xxs },
  hiddenBadge: {
    position: 'absolute',
    left: spacing.xs,
    top: spacing.xs,
    backgroundColor: colors.dangerStrong,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xxs,
    borderRadius: radii.pill,
  },
  demoLink: { alignSelf: 'flex-start', minHeight: spacing.xl },
  underline: { textDecorationLine: 'underline' },
  dim: {
    ...StyleSheet.absoluteFill,
    backgroundColor: colors.overlay,
    alignItems: 'center',
    justifyContent: 'center',
  },
  backdrop: { flex: 1, backgroundColor: colors.overlay, justifyContent: 'flex-end' },
  sheet: {
    alignSelf: 'center',
    width: '100%',
    maxWidth: CONTENT_MAX_WIDTH,
    backgroundColor: colors.surface,
    borderTopLeftRadius: radii.lg,
    borderTopRightRadius: radii.lg,
    padding: spacing.lg,
    gap: spacing.sm,
  },
  menu: { gap: spacing.xs },
  uploadAction: { minHeight: MIN_TOUCH / 2, justifyContent: 'center' },
  menuRow: {
    minHeight: MIN_TOUCH,
    justifyContent: 'center',
    paddingHorizontal: spacing.sm,
    borderRadius: radii.sm,
  },
  menuRowPressed: { backgroundColor: colors.primarySoft },
  viewer: { flex: 1, backgroundColor: colors.night },
  viewerBar: { paddingHorizontal: spacing.lg, alignItems: 'flex-end' },
  viewerBody: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: spacing.lg },
  viewerGallery: { width: '100%', maxWidth: CONTENT_MAX_WIDTH, aspectRatio: PHOTO_ASPECT },
});
