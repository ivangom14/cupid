// Operaciones de fotos en cuentas (Fase 4): cada una se ejecuta contra el repositorio y la lista
// solo cambia con la respuesta del servidor. Subidas con estado (progreso, reintento, cancelación).
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef, useState } from 'react';

import { useRepositories } from '@/data/DataSourceProvider';
import {
  ConnectionError,
  PhotoOperationError,
  type MyPhoto,
  type PhotoCrop,
  type PhotoFailureCode,
  type PhotoUploadInput,
  type PhotoUploadPhase,
} from '@/domain/profile';
import { MY_PHOTOS_KEY, MY_PROFILE_KEY } from '@/features/profile-editor/hooks';

/** Operaciones sueltas (encuadre, orden, borrado): invalidan perfil y fotos al terminar. */
export function usePhotoMutations() {
  const { me } = useRepositories();
  const client = useQueryClient();
  const invalidate = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: MY_PROFILE_KEY }),
      client.invalidateQueries({ queryKey: MY_PHOTOS_KEY }),
    ]);
  const crop = useMutation({
    mutationFn: ({ id, crop: next }: { id: string; crop: PhotoCrop }) =>
      me.updatePhotoCrop(id, next),
    onSuccess: invalidate,
  });
  const reorder = useMutation({
    mutationFn: (ids: string[]) => me.reorderPhotos(ids),
    onSuccess: invalidate,
  });
  const remove = useMutation({
    mutationFn: (id: string) => me.deletePhoto(id),
    onSuccess: invalidate,
  });
  return { crop, reorder, remove };
}

export type UploadFailure = PhotoFailureCode | 'connection' | 'other';

export interface UploadItem {
  /** `clientUploadId`: estable por intento (reintentar nunca duplica la foto). */
  key: string;
  input: PhotoUploadInput;
  /** Vista previa local (la foto elegida), para pintar la tarjeta mientras sube. */
  preview: MyPhoto;
  status: 'uploading' | 'error';
  phase: PhotoUploadPhase;
  /** 0–1 si la plataforma informa del progreso de la transferencia. */
  progress: number | null;
  error?: UploadFailure;
}

export function failureOf(error: unknown): UploadFailure {
  if (error instanceof PhotoOperationError) return error.code;
  if (error instanceof ConnectionError) return 'connection';
  return 'other';
}

/** Mensaje en español de un fallo de foto (nunca el texto del servidor). */
export function uploadFailureMessage(code: UploadFailure, maxMb: number): string {
  switch (code) {
    case 'file_too_large':
      return `La foto pesa demasiado: el máximo es ${maxMb} MB.`;
    case 'unsupported_media_type':
      return 'Ese formato no es compatible. Usa una foto JPEG, PNG o WebP.';
    case 'photo_limit_reached':
      return 'Ya tienes el máximo de fotos. Elimina alguna para añadir otra.';
    case 'rate_limited':
      return 'Has subido muchas fotos seguidas. Espera un momento e inténtalo de nuevo.';
    case 'invalid_image':
      return 'No hemos podido leer esa foto. Prueba con otra imagen.';
    case 'too_small':
      return 'La foto es demasiado pequeña.';
    case 'dimensions_too_large':
      return 'La foto es demasiado grande en píxeles. Prueba con otra.';
    case 'invalid_aspect':
      return 'La proporción de la foto es demasiado extrema. Prueba con otra.';
    case 'invalid_crop':
      return 'El encuadre no es válido. Ajústalo e inténtalo de nuevo.';
    case 'upload_not_pending':
      return 'La subida ha caducado. Vuelve a elegir la foto.';
    case 'connection':
      return 'Sin conexión. Comprueba tu red e inténtalo de nuevo.';
    default:
      return 'No se ha podido subir la foto.';
  }
}

interface QueueOptions {
  /** La foto está lista en el servidor (con la lista completa ya recargada si se pudo). */
  onUploaded: (photo: MyPhoto, item: UploadItem) => Promise<void> | void;
}

/**
 * Cola de subidas de una pantalla. Cada subida va por `me.uploadPhoto`; los estados son «Subiendo… N %»,
 * «Procesando…» y error (con reintento y descarte). Al desmontar se cancela todo lo que esté en vuelo.
 */
export function useUploadQueue({ onUploaded }: QueueOptions) {
  const { me } = useRepositories();
  const client = useQueryClient();
  const [items, setItems] = useState<UploadItem[]>([]);
  const controllers = useRef(new Map<string, AbortController>());
  const mounted = useRef(true);
  const onUploadedRef = useRef(onUploaded);
  useEffect(() => {
    onUploadedRef.current = onUploaded;
  });

  useEffect(() => {
    mounted.current = true;
    const live = controllers.current;
    return () => {
      mounted.current = false;
      for (const controller of live.values()) controller.abort();
      live.clear();
    };
  }, []);

  const patch = useCallback((key: string, change: Partial<UploadItem>) => {
    if (!mounted.current) return;
    setItems((current) => current.map((i) => (i.key === key ? { ...i, ...change } : i)));
  }, []);

  const run = useCallback(
    async (item: UploadItem) => {
      const controller = new AbortController();
      controllers.current.set(item.key, controller);
      patch(item.key, {
        status: 'uploading',
        phase: 'reserving',
        progress: null,
        error: undefined,
      });
      try {
        const photo = await me.uploadPhoto(item.input, {
          signal: controller.signal,
          onPhase: (phase) => patch(item.key, { phase }),
          onProgress: (fraction) => patch(item.key, { progress: fraction }),
        });
        if (!mounted.current) return;
        // La tarjeta sigue «Procesando…» hasta que la lista del servidor está cargada.
        await onUploadedRef.current(photo, item);
        if (mounted.current) setItems((current) => current.filter((i) => i.key !== item.key));
        await Promise.all([
          client.invalidateQueries({ queryKey: MY_PROFILE_KEY }),
          client.invalidateQueries({ queryKey: MY_PHOTOS_KEY }),
        ]);
      } catch (error) {
        const code = failureOf(error);
        if (code === 'cancelled' || !mounted.current) {
          if (mounted.current) setItems((current) => current.filter((i) => i.key !== item.key));
          return;
        }
        patch(item.key, { status: 'error', error: code });
      } finally {
        controllers.current.delete(item.key);
      }
    },
    [me, client, patch],
  );

  const start = useCallback(
    (item: Omit<UploadItem, 'status' | 'phase' | 'progress' | 'error'>) => {
      const full: UploadItem = { ...item, status: 'uploading', phase: 'reserving', progress: null };
      setItems((current) => [...current.filter((i) => i.key !== full.key), full]);
      void run(full);
    },
    [run],
  );

  /** Reintenta con el MISMO `clientUploadId`: el servidor no crea una foto duplicada. */
  const retry = useCallback(
    (key: string) => {
      const found = items.find((i) => i.key === key);
      if (found) void run(found);
    },
    [items, run],
  );

  const cancel = useCallback((key: string) => controllers.current.get(key)?.abort(), []);
  const discard = useCallback((key: string) => {
    controllers.current.get(key)?.abort();
    setItems((current) => current.filter((i) => i.key !== key));
  }, []);

  return { items, start, retry, cancel, discard };
}

/** UUID v4 para `clientUploadId` (clave de idempotencia; no es un secreto). */
export function newClientUploadId(): string {
  const c = globalThis.crypto as { randomUUID?: () => string } | undefined;
  if (c?.randomUUID) return c.randomUUID();
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (ch) => {
    const r = Math.floor(Math.random() * 16);
    return (ch === 'x' ? r : (r & 0x3) | 0x8).toString(16);
  });
}
