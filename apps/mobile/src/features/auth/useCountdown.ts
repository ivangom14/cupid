import { useCallback, useEffect, useState } from 'react';

/** Cuenta atrás en segundos (para «Reenviar código»). */
export function useCountdown(initial: number) {
  const [left, setLeft] = useState(initial);
  useEffect(() => {
    if (left <= 0) return;
    const id = setTimeout(() => setLeft((n) => n - 1), 1000);
    return () => clearTimeout(id);
  }, [left]);
  const restart = useCallback((seconds: number) => setLeft(seconds), []);
  return { left, restart };
}
