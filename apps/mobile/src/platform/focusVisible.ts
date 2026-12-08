/**
 * Foco visible solo con teclado. En nativo no hay anillo de foco: el hook devuelve siempre `false`
 * y no añade manejadores. La versión web está en `focusVisible.web.ts`.
 */
export interface FocusVisibleHandlers {
  onFocus?: (event: unknown) => void;
  onBlur?: (event: unknown) => void;
}

export function useFocusVisible(): { focusVisible: boolean; focusProps: FocusVisibleHandlers } {
  return { focusVisible: false, focusProps: {} };
}
