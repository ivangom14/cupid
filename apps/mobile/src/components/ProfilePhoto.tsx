import { useEffect, useMemo, useState } from 'react';
import {
  Image,
  Platform,
  StyleSheet,
  View,
  type LayoutChangeEvent,
  type StyleProp,
  type ViewStyle,
} from 'react-native';

import { colors } from '@/design';
import type { PublicProfile } from '@/domain';

import { Portrait } from './Portrait';
import { computeCrop } from './photoCrop';

/**
 * Precarga una foto (la siguiente de la galería) sin red para los módulos locales de la demo:
 * solo hay `prefetch` real con URL remotas o, en web, con el recurso resuelto del módulo.
 */
export function prefetchPhoto(photo: PublicProfile['photos'][number] | undefined): void {
  if (!photo || typeof Image.prefetch !== 'function') return;
  try {
    let uri: string | undefined;
    if (typeof photo.source === 'number') {
      if (Platform.OS === 'web') uri = Image.resolveAssetSource(photo.source)?.uri;
    } else {
      uri = photo.source.uri;
    }
    if (uri) void Promise.resolve(Image.prefetch(uri)).catch(() => undefined);
  } catch {
    // La precarga es opcional.
  }
}

/** Número de imágenes de la galería: fotos si las hay; si no, retratos ilustrados. */
export function mediaCount(profile: PublicProfile): number {
  return Math.max(1, profile.photos.length || profile.portraits.length);
}

/** Espera antes del único reintento automático de una imagen que falló. */
export const PHOTO_RETRY_MS = 5_000;

interface Props {
  profile: PublicProfile;
  /** Posición en la galería (0 = principal). */
  index?: number;
  style?: StyleProp<ViewStyle>;
  radius?: number;
  /**
   * `head`: miniaturas y avatares, la foto se amplía hasta que la cara ocupe ~55 % del ancho
   * (y el retrato ilustrado de respaldo se encuadra en la cabeza).
   */
  crop?: 'full' | 'head';
  testID?: string;
}

/**
 * Imagen de perfil con respaldo. Punto ÚNICO de carga de fotos: hoy usa `Image` de React Native
 * (módulos locales de la demo o URL remotas); si en el futuro se adopta caché/blurhash
 * (p. ej. `expo-image`), solo cambia este archivo.
 * Si la foto no existe o falla al cargar, muestra el retrato ilustrado del mismo índice.
 */
export function ProfilePhoto({ profile, index = 0, style, radius = 0, crop, testID }: Props) {
  const photo = profile.photos[index];
  const source = crop === 'head' && photo?.thumbSource ? photo.thumbSource : photo?.source;
  // El fallo se recuerda por URL (no por foto): una URL renovada se vuelve a intentar.
  const sourceKey =
    source === undefined ? '' : String(typeof source === 'number' ? source : source.uri);
  const [failure, setFailure] = useState<{ key: string; count: number; showing: boolean } | null>(
    null,
  );
  const failed = failure?.key === sourceKey && failure.showing;
  const retryPending = failed && failure?.count === 1;
  useEffect(() => {
    if (!retryPending) return;
    const timer = setTimeout(
      () => setFailure((f) => (f ? { ...f, showing: false } : f)),
      PHOTO_RETRY_MS,
    );
    return () => clearTimeout(timer);
  }, [retryPending, sourceKey]);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const portraits = profile.portraits;
  const fallback = portraits[index % Math.max(1, portraits.length)] ?? portraits[0];

  const rect = useMemo(
    () =>
      photo && size && photo.width && photo.height
        ? computeCrop({
            imageWidth: photo.width,
            imageHeight: photo.height,
            containerWidth: size.w,
            containerHeight: size.h,
            focus: photo.focus,
            crop: photo.crop,
            faceSize: photo.faceSize,
            mode: crop === 'head' ? 'head' : 'cover',
          })
        : null,
    [photo, size, crop],
  );
  const onLayout = (e: LayoutChangeEvent) => {
    const { width, height } = e.nativeEvent.layout;
    setSize((prev) =>
      prev && prev.w === width && prev.h === height ? prev : { w: width, h: height },
    );
  };

  if (photo && source !== undefined && !failed) {
    // Con dimensiones conocidas, la imagen espera a la medida del contenedor (evita un salto de encuadre).
    const awaitingLayout = !!photo.width && !!photo.height && !rect;
    return (
      <View
        style={[styles.box, { borderRadius: radius }, style]}
        testID={testID}
        onLayout={onLayout}
      >
        <Image
          source={source}
          accessibilityRole="image"
          accessibilityLabel={`Foto ${index + 1} de ${profile.displayName}: ${photo.alt}`}
          style={
            rect
              ? {
                  position: 'absolute',
                  left: rect.left,
                  top: rect.top,
                  width: rect.width,
                  height: rect.height,
                }
              : [StyleSheet.absoluteFill, awaitingLayout && size === null && styles.pending]
          }
          resizeMode={rect ? 'stretch' : 'cover'}
          onError={() =>
            setFailure((f) => ({
              key: sourceKey,
              count: f?.key === sourceKey ? f.count + 1 : 1,
              showing: true,
            }))
          }
        />
      </View>
    );
  }
  if (!fallback) {
    return <View style={[styles.box, styles.empty, { borderRadius: radius }, style]} />;
  }
  return (
    <Portrait
      spec={fallback}
      name={profile.displayName}
      radius={radius}
      crop={crop}
      style={style}
      testID={testID}
    />
  );
}

const styles = StyleSheet.create({
  box: { overflow: 'hidden', backgroundColor: colors.backgroundAlt },
  pending: { opacity: 0 },
  empty: { backgroundColor: colors.border },
});
