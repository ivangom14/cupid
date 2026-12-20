import { useEffect, useState } from 'react';
import { Platform } from 'react-native';

/**
 * Alto que ocupa el teclado en WEB (Safari de iPhone no redimensiona el viewport de diseño al abrir
 * el teclado: solo cambia el `visualViewport`). En nativo devuelve 0 (iOS usa `KeyboardAvoidingView`;
 * Android redimensiona la ventana). Se aplica como relleno inferior para que el compositor no quede
 * tapado.
 */
export function useKeyboardInset(): number {
  const [inset, setInset] = useState(0);
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof window === 'undefined' || !window.visualViewport) return;
    const vv = window.visualViewport;
    const update = () => {
      const covered = window.innerHeight - vv.height - vv.offsetTop;
      // Los pequeños cambios (barra de direcciones) no son un teclado.
      setInset(covered > 80 ? Math.round(covered) : 0);
    };
    update();
    vv.addEventListener('resize', update);
    vv.addEventListener('scroll', update);
    return () => {
      vv.removeEventListener('resize', update);
      vv.removeEventListener('scroll', update);
    };
  }, []);
  return inset;
}
