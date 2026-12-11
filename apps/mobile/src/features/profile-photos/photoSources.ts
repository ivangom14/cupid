import * as ImagePicker from 'expo-image-picker';
import { Platform } from 'react-native';

import {
  PROFILE_LIMITS,
  validatePhoto,
  type FieldError,
  type MyPhoto,
  type PhotoMimeType,
} from '@/domain';

/** Foto elegida en el dispositivo, aún sin validar (el MIME puede no ser compatible). */
export interface DeviceCandidate {
  uri: string;
  width: number;
  height: number;
  mimeType: string;
  byteSize: number | null;
}

export type DevicePickResult =
  { status: 'cancelled' } | { status: 'denied' } | { status: 'picked'; candidate: DeviceCandidate };

export type DevicePickSource = 'library' | 'camera';

/**
 * Las fotos de prueba (ficticias) solo existen en la demo: se desactivan con `EXPO_PUBLIC_DATA_SOURCE=api`
 * (misma regla que el resto de datos simulados; en producción la fuente de datos nunca es `mock`).
 */
export function isDemoPhotoSourceEnabled(): boolean {
  return process.env.EXPO_PUBLIC_DATA_SOURCE !== 'api';
}

const EXTENSION_MIME: Record<string, string> = {
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  png: 'image/png',
  webp: 'image/webp',
  heic: 'image/heic',
  heif: 'image/heic',
};

/** Normaliza el MIME (`image/jpg` → `image/jpeg`) o lo deduce de la extensión. */
export function resolveMimeType(
  mimeType: string | null | undefined,
  nameOrUri: string | null | undefined,
): string {
  const declared = mimeType?.trim().toLowerCase();
  if (declared) return declared === 'image/jpg' ? 'image/jpeg' : declared;
  const match = /\.([a-z0-9]+)(?:[?#].*)?$/i.exec(nameOrUri ?? '');
  const ext = match?.[1]?.toLowerCase();
  return (ext && EXTENSION_MIME[ext]) || '';
}

const PICKER_OPTIONS: ImagePicker.ImagePickerOptions = {
  mediaTypes: ['images'],
  allowsMultipleSelection: false,
  exif: false,
  quality: 0.8,
  // iOS: pide la representación compatible (JPEG) en vez de HEIC, que el servidor no admite.
  ...(Platform.OS === 'ios' && ImagePicker.UIImagePickerPreferredAssetRepresentationMode
    ? {
        preferredAssetRepresentationMode:
          ImagePicker.UIImagePickerPreferredAssetRepresentationMode.Compatible,
      }
    : {}),
};

function toResult(result: ImagePicker.ImagePickerResult): DevicePickResult {
  const asset = result.canceled ? undefined : result.assets[0];
  if (!asset) return { status: 'cancelled' };
  return {
    status: 'picked',
    candidate: {
      uri: asset.uri,
      width: asset.width,
      height: asset.height,
      mimeType: resolveMimeType(asset.mimeType, asset.fileName ?? asset.uri),
      byteSize: typeof asset.fileSize === 'number' ? asset.fileSize : null,
    },
  };
}

/**
 * Abre la fototeca (o la cámara) del dispositivo. No sube nada y no lee EXIF. Cancelar no es un error;
 * un permiso de cámara denegado devuelve `denied`; si el selector falla, la promesa se rechaza.
 * IMPORTANTE: con `library` el selector se invoca de forma síncrona (sin `await` antes), para que en
 * web el `<input type=file>` conserve la activación del usuario del clic.
 */
export async function pickDevicePhoto(
  source: DevicePickSource = 'library',
): Promise<DevicePickResult> {
  if (source === 'library') {
    return toResult(await ImagePicker.launchImageLibraryAsync(PICKER_OPTIONS));
  }
  const permission = await ImagePicker.requestCameraPermissionsAsync();
  if (!permission.granted) return { status: 'denied' };
  return toResult(await ImagePicker.launchCameraAsync(PICKER_OPTIONS));
}

/**
 * Valida con las reglas del dominio. Si el selector no informa del tamaño, no se puede comprobar
 * en el cliente (el servidor lo hará al subir en la Fase 4): se valida con un tamaño neutro.
 */
export function validateCandidate(candidate: DeviceCandidate): FieldError[] {
  return validatePhoto({
    mimeType: candidate.mimeType,
    byteSize: candidate.byteSize ?? 1,
    width: candidate.width,
    height: candidate.height,
  });
}

let counter = 0;

export function candidateToPhoto(candidate: DeviceCandidate): MyPhoto {
  counter += 1;
  return {
    id: `device-${Date.now().toString(36)}-${counter}`,
    ref: { kind: 'device', uri: candidate.uri },
    source: { uri: candidate.uri },
    width: candidate.width,
    height: candidate.height,
    mimeType: candidate.mimeType as PhotoMimeType,
    byteSize: candidate.byteSize,
    processingStatus: 'ready',
    moderationStatus: 'not_reviewed',
  };
}

/** Mensaje al elegir una foto: aclara el caso HEIC (iOS que no convirtió a JPEG). */
export function photoPickMessage(
  candidate: DeviceCandidate,
  errors: readonly FieldError[],
): string {
  if (candidate.mimeType === 'image/heic' || candidate.mimeType === 'image/heif') {
    return 'Esa foto está en formato HEIC, que todavía no admitimos. Elige otra o cambia el formato de la cámara a «Más compatible» en los Ajustes del dispositivo.';
  }
  return photoErrorMessage(errors);
}

/** Mensaje en español para el primer error de validación de una foto. */
export function photoErrorMessage(errors: readonly FieldError[]): string {
  const first = errors[0];
  if (!first) return '';
  const maxMb = Math.round(PROFILE_LIMITS.photoMaxBytes / (1024 * 1024));
  switch (first.code) {
    case 'unsupported_type':
      return 'Ese formato no es compatible. Usa una foto JPEG, PNG o WebP.';
    case 'file_too_large':
      return `La foto pesa demasiado: el máximo es ${maxMb} MB.`;
    case 'too_small':
      return `La foto es demasiado pequeña: su lado menor debe medir al menos ${PROFILE_LIMITS.photoMinDimension} px.`;
    default:
      return 'No se pudo usar esa foto. Prueba con otra.';
  }
}
