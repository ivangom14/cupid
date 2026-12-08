import { useMemo } from 'react';
import {
  Image,
  Modal,
  Platform,
  StyleSheet,
  useWindowDimensions,
  View,
  type ImageSourcePropType,
  type ViewStyle,
} from 'react-native';
import {
  GestureDetector,
  GestureHandlerRootView,
  usePanGesture,
  usePinchGesture,
} from 'react-native-gesture-handler';
import Animated, { useAnimatedStyle, useSharedValue } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppText, Button, IconButton } from '@/components';
import { colors, CONTENT_MAX_WIDTH, radii, spacing } from '@/design';
import type { PhotoCrop } from '@/domain';

import {
  clampNumber,
  clampTranslation,
  fitFrame,
  initialState,
  stateToCrop,
  zoomAround,
  type Size,
} from './cropEditorMath';

export interface CropEditorImage {
  /** Origen de la imagen (`uri` o `source`); se muestra sin recortar ni deformar. */
  uri?: string;
  source?: ImageSourcePropType;
  /** Dimensiones en píxeles de la imagen ORIENTADA (las que entrega el selector). */
  width: number;
  height: number;
}

export interface PhotoCropEditorProps {
  visible: boolean;
  image: CropEditorImage;
  /** Encuadre guardado. Sin él se parte del encuadre por defecto (centrado o según `focus`). */
  initialCrop?: PhotoCrop;
  focus?: { x: number; y: number };
  onCancel: () => void;
  onSave: (crop: PhotoCrop) => void;
}

/** Zoom de los botones −/+ (multiplicador por pulsación). */
const ZOOM_STEP = 1.25;
const HEADER_HEIGHT = 56;
const CONTROLS_HEIGHT = 184;
const STAGE_PAD = spacing.lg;

/**
 * Editor de encuadre a pantalla completa (modal propio). El encuadre se devuelve como rectángulo
 * normalizado (`PhotoCrop`); la imagen original no se modifica, así que nunca hay doble recorte.
 */
export function PhotoCropEditor(props: PhotoCropEditorProps) {
  return (
    <Modal
      visible={props.visible}
      animationType="fade"
      onRequestClose={props.onCancel}
      statusBarTranslucent
      accessibilityViewIsModal
    >
      {props.visible ? (
        <GestureHandlerRootView style={styles.root}>
          <EditorBody key={props.image.uri ?? String(props.image.source ?? 'img')} {...props} />
        </GestureHandlerRootView>
      ) : null}
    </Modal>
  );
}

const webNoTouchAction = (Platform.OS === 'web' ? { touchAction: 'none' } : {}) as ViewStyle;

function EditorBody({ image, initialCrop, focus, onCancel, onSave }: PhotoCropEditorProps) {
  const insets = useSafeAreaInsets();
  const window = useWindowDimensions();

  const size = useMemo<Size>(
    () => ({ width: image.width, height: image.height }),
    [image.width, image.height],
  );
  const availH = window.height - insets.top - insets.bottom - HEADER_HEIGHT - CONTROLS_HEIGHT;
  const availW = Math.min(window.width, CONTENT_MAX_WIDTH + 2 * spacing.lg) - 2 * spacing.lg;
  const frame = useMemo<Size>(() => fitFrame(availW, availH - 2 * STAGE_PAD), [availW, availH]);
  const stage = { width: window.width, height: frame.height + 2 * STAGE_PAD };
  const ox = (stage.width - frame.width) / 2;
  const oy = STAGE_PAD;

  const start = useMemo(
    () => initialState(size, frame, initialCrop, focus),
    // Se calcula al abrir (y si cambia el tamaño de ventana); los gestos parten del estado vivo.
    [size, frame, initialCrop, focus],
  );
  const scale = useSharedValue(start.scale);
  const tx = useSharedValue(start.tx);
  const ty = useSharedValue(start.ty);

  const pan = usePanGesture({
    onUpdate: (e) => {
      'worklet';
      const next = clampTranslation(
        tx.get() + e.changeX,
        ty.get() + e.changeY,
        scale.get(),
        size,
        frame,
      );
      tx.set(next.tx);
      ty.set(next.ty);
    },
  });
  const pinch = usePinchGesture({
    simultaneousWith: pan,
    onUpdate: (e) => {
      'worklet';
      const next = zoomAround(
        { scale: scale.get(), tx: tx.get(), ty: ty.get() },
        scale.get() * e.scaleChange,
        e.focalX - ox,
        e.focalY - oy,
        size,
        frame,
      );
      scale.set(next.scale);
      tx.set(next.tx);
      ty.set(next.ty);
    },
  });

  const apply = (s: { scale: number; tx: number; ty: number }) => {
    scale.set(s.scale);
    tx.set(s.tx);
    ty.set(s.ty);
  };
  const zoomBy = (factor: number) =>
    apply(
      zoomAround(
        { scale: scale.get(), tx: tx.get(), ty: ty.get() },
        scale.get() * factor,
        frame.width / 2,
        frame.height / 2,
        size,
        frame,
      ),
    );
  const reset = () => apply(initialState(size, frame, undefined, focus));
  const save = () => {
    const raw = stateToCrop({ scale: scale.get(), tx: tx.get(), ty: ty.get() }, size, frame);
    // Solo se corrigen errores de redondeo en los bordes: el rectángulo queda dentro de la imagen.
    onSave({
      width: raw.width,
      height: raw.height,
      x: clampNumber(raw.x, 0, Math.max(0, 1 - raw.width)),
      y: clampNumber(raw.y, 0, Math.max(0, 1 - raw.height)),
    });
  };

  const imageStyle = useAnimatedStyle(() => ({
    position: 'absolute',
    left: ox + tx.get(),
    top: oy + ty.get(),
    width: size.width * scale.get(),
    height: size.height * scale.get(),
  }));

  const source = image.source ?? (image.uri ? { uri: image.uri } : undefined);

  return (
    <View
      style={[styles.body, { paddingTop: insets.top, paddingBottom: insets.bottom }]}
      testID="crop-editor"
    >
      <View style={styles.header}>
        <AppText variant="title" tone="onPrimary" accessibilityRole="header">
          Ajustar encuadre
        </AppText>
        <AppText variant="caption" tone="onPrimary">
          Arrastra y pellizca para elegir qué se ve
        </AppText>
      </View>

      <View style={styles.stageWrap}>
        <GestureDetector gesture={pinch}>
          <View
            style={[styles.stage, stage, webNoTouchAction]}
            accessible
            accessibilityLabel="Área de encuadre. Arrastra para mover la foto y pellizca para ampliar; también puedes usar los botones de zoom."
            testID="crop-editor-stage"
          >
            <GestureDetector gesture={pan}>
              <View style={StyleSheet.absoluteFill} testID="crop-editor-pan">
                {source ? (
                  <Animated.View style={imageStyle} pointerEvents="none">
                    <Image
                      source={source}
                      style={StyleSheet.absoluteFill}
                      resizeMode="stretch"
                      accessibilityIgnoresInvertColors
                      testID="crop-editor-image"
                    />
                  </Animated.View>
                ) : null}
                {/* Exterior oscurecido: cuatro paños alrededor del marco. */}
                <View style={[styles.dim, { left: 0, top: 0, width: stage.width, height: oy }]} />
                <View
                  style={[
                    styles.dim,
                    { left: 0, top: oy + frame.height, width: stage.width, height: STAGE_PAD },
                  ]}
                />
                <View style={[styles.dim, { left: 0, top: oy, width: ox, height: frame.height }]} />
                <View
                  style={[
                    styles.dim,
                    { left: ox + frame.width, top: oy, width: ox, height: frame.height },
                  ]}
                />
                <View
                  pointerEvents="none"
                  style={[
                    styles.frame,
                    { left: ox, top: oy, width: frame.width, height: frame.height },
                  ]}
                  testID="crop-editor-frame"
                />
              </View>
            </GestureDetector>
          </View>
        </GestureDetector>
      </View>

      <View style={styles.controls}>
        <View style={styles.zoomRow}>
          <IconButton
            label="Alejar"
            size="sm"
            onPress={() => zoomBy(1 / ZOOM_STEP)}
            testID="crop-editor-zoom-out"
          >
            <AppText variant="title">−</AppText>
          </IconButton>
          <AppText variant="caption" tone="onPrimary">
            Zoom
          </AppText>
          <IconButton
            label="Acercar"
            size="sm"
            onPress={() => zoomBy(ZOOM_STEP)}
            testID="crop-editor-zoom-in"
          >
            <AppText variant="title">+</AppText>
          </IconButton>
        </View>
        <View style={styles.actions}>
          <Button label="Restablecer" variant="ghost" onPress={reset} testID="crop-editor-reset" />
          <View style={styles.actionsMain}>
            <Button
              label="Cancelar"
              variant="secondary"
              onPress={onCancel}
              style={styles.flex}
              testID="crop-editor-cancel"
            />
            <Button label="Guardar" onPress={save} style={styles.flex} testID="crop-editor-save" />
          </View>
        </View>
      </View>
    </View>
  );
}

const DIM = 'rgba(26, 20, 51, 0.62)';

const styles = StyleSheet.create({
  root: { flex: 1 },
  flex: { flex: 1 },
  body: { flex: 1, backgroundColor: colors.night },
  header: { height: HEADER_HEIGHT, paddingHorizontal: spacing.lg, justifyContent: 'center' },
  stageWrap: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  stage: { overflow: 'hidden', backgroundColor: colors.night },
  dim: { position: 'absolute', backgroundColor: DIM },
  frame: {
    position: 'absolute',
    borderWidth: 2,
    borderColor: colors.onPrimary,
    borderRadius: radii.xs,
  },
  controls: { height: CONTROLS_HEIGHT, paddingHorizontal: spacing.lg, gap: spacing.md },
  zoomRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.lg,
  },
  actions: { gap: spacing.sm },
  actionsMain: { flexDirection: 'row', gap: spacing.sm },
});
