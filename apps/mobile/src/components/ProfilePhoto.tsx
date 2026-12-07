import { useState } from 'react';
import { Image, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';

import { colors } from '@/design';
import type { PublicProfile } from '@/domain';

import { Portrait } from './Portrait';

/** Número de imágenes de la galería: fotos si las hay; si no, retratos ilustrados. */
export function mediaCount(profile: PublicProfile): number {
  return Math.max(1, profile.photos.length || profile.portraits.length);
}

interface Props {
  profile: PublicProfile;
  /** Posición en la galería (0 = principal). */
  index?: number;
  style?: StyleProp<ViewStyle>;
  radius?: number;
  /** Encuadre del retrato ilustrado de respaldo. */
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
  const [failedId, setFailedId] = useState<string | null>(null);
  const portraits = profile.portraits;
  const fallback = portraits[index % Math.max(1, portraits.length)] ?? portraits[0];

  if (photo && failedId !== photo.id) {
    return (
      <View style={[styles.box, { borderRadius: radius }, style]} testID={testID}>
        <Image
          source={photo.source}
          accessibilityRole="image"
          accessibilityLabel={`Foto ${index + 1} de ${profile.displayName}: ${photo.alt}`}
          style={StyleSheet.absoluteFill}
          resizeMode="cover"
          onError={() => setFailedId(photo.id)}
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
  empty: { backgroundColor: colors.border },
});
