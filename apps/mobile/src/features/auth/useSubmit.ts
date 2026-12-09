import { useCallback, useEffect, useRef, useState } from 'react';

import { errorMessage } from '@/domain/auth';

export interface SubmitResult {
  ok: boolean;
  error?: unknown;
}

/**
 * Envío de formulario: estado de carga, mensaje de error ya traducido y prevención de doble envío
 * (un segundo `run` mientras hay uno en curso se ignora).
 */
export function useSubmit() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const running = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const run = useCallback(async (action: () => Promise<unknown>): Promise<SubmitResult> => {
    if (running.current) return { ok: false };
    running.current = true;
    setBusy(true);
    setError(null);
    try {
      await action();
      return { ok: true };
    } catch (e) {
      if (mounted.current) setError(errorMessage(e));
      return { ok: false, error: e };
    } finally {
      running.current = false;
      if (mounted.current) setBusy(false);
    }
  }, []);

  return { busy, error, setError, run };
}
