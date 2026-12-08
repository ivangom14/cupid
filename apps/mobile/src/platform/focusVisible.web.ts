import { useCallback, useMemo, useState } from 'react';

import type { FocusVisibleHandlers } from './focusVisible';

/**
 * Foco visible solo con teclado (equivalente a `:focus-visible`).
 * Pressable de react-native-web marca `focused` también al tocar o hacer clic; aquí se decide
 * al recibir el foco: con `element.matches(':focus-visible')` y, si el navegador no lo soporta,
 * con la última modalidad de entrada (teclado vs puntero).
 */
type Modality = 'keyboard' | 'pointer';
let modality: Modality = 'pointer';
let tracking = false;

function trackModality() {
  if (tracking || typeof document === 'undefined') return;
  tracking = true;
  const set = (m: Modality) => () => {
    modality = m;
  };
  document.addEventListener('keydown', set('keyboard'), true);
  for (const type of ['pointerdown', 'mousedown', 'touchstart']) {
    document.addEventListener(type, set('pointer'), true);
  }
}
trackModality();

/** Pura y exportada para pruebas: ¿este foco debe mostrar el anillo? */
export function isKeyboardFocus(
  element: { matches?: (selector: string) => boolean } | null | undefined,
  lastModality: Modality = modality,
): boolean {
  if (element && typeof element.matches === 'function') {
    try {
      return element.matches(':focus-visible');
    } catch {
      // Selector no soportado: se recurre a la modalidad de entrada.
    }
  }
  return lastModality === 'keyboard';
}

export function useFocusVisible(): { focusVisible: boolean; focusProps: FocusVisibleHandlers } {
  const [focusVisible, setFocusVisible] = useState(false);
  const onFocus = useCallback((event: unknown) => {
    const e = event as { currentTarget?: unknown; target?: unknown } | undefined;
    setFocusVisible(isKeyboardFocus((e?.currentTarget ?? e?.target) as never));
  }, []);
  const onBlur = useCallback(() => setFocusVisible(false), []);
  const focusProps = useMemo(() => ({ onFocus, onBlur }), [onFocus, onBlur]);
  return { focusVisible, focusProps };
}
