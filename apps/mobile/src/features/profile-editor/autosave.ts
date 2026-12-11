import { useCallback, useEffect, useRef, useState } from 'react';

import { ConnectionError } from '@/domain/profile';

/** Autoguardado del borrador (demo: local y rápido). */
export const DRAFT_AUTOSAVE_MS = 600;
/** Autoguardado del borrador en cuentas (servidor): ≥ 1,5 s tras el último cambio. */
export const DRAFT_AUTOSAVE_SERVER_MS = 1500;
/** Reintento del autoguardado tras un fallo de conexión. */
export const DRAFT_RETRY_MS = 10_000;

export type AutosaveStatus = 'idle' | 'saving' | 'saved' | 'offline' | 'failed';

export const AUTOSAVE_LABEL: Record<Exclude<AutosaveStatus, 'idle'>, string> = {
  saving: 'Guardando…',
  saved: 'Cambios guardados',
  offline: 'Sin conexión: cambios pendientes',
  failed: 'No se ha podido guardar el borrador',
};

/**
 * Autoguardado con *debounce* de `snapshot` (objeto nuevo en cada cambio). No guarda en el primer
 * render ni mientras no haya cambios (`markDirty`). `track` activa el indicador de estado (cuentas).
 */
export function useDraftAutosave<T>({
  snapshot,
  save,
  delayMs,
  track,
}: {
  snapshot: T;
  save: (snapshot: T) => Promise<unknown>;
  delayMs: number;
  track: boolean;
}) {
  const [status, setStatus] = useState<AutosaveStatus>('idle');
  const [retry, setRetry] = useState(0);
  const dirty = useRef(false);
  const saveRef = useRef(save);
  useEffect(() => {
    saveRef.current = save;
  });
  const markDirty = useCallback(() => {
    dirty.current = true;
  }, []);

  useEffect(() => {
    if (!dirty.current) return;
    let active = true;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    const timer = setTimeout(() => {
      if (track) setStatus('saving');
      saveRef
        .current(snapshot)
        .then(() => {
          if (active && track) setStatus('saved');
        })
        .catch((error: unknown) => {
          if (!active || !track) return;
          if (error instanceof ConnectionError) {
            setStatus('offline');
            retryTimer = setTimeout(() => setRetry((n) => n + 1), DRAFT_RETRY_MS);
          } else {
            setStatus('failed');
          }
        });
    }, delayMs);
    return () => {
      active = false;
      clearTimeout(timer);
      if (retryTimer) clearTimeout(retryTimer);
    };
  }, [snapshot, delayMs, track, retry]);

  return { status, markDirty };
}
