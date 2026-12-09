import { useCallback, useEffect, useRef, useState } from 'react';

import { errorMessage } from '@/domain/auth';

/** Carga de datos de una vez con error ya traducido y recarga manual. */
export function useAsync<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const loader = useRef(load);
  const alive = useRef(true);
  useEffect(() => {
    loader.current = load;
  });
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const fetchOnce = useCallback(async () => {
    try {
      const value = await loader.current();
      if (alive.current) {
        setData(value);
        setError(null);
      }
    } catch (e) {
      if (alive.current) setError(errorMessage(e));
    } finally {
      if (alive.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchOnce();
  }, [fetchOnce]);

  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    await fetchOnce();
  }, [fetchOnce]);

  return { data, error, loading, reload };
}
