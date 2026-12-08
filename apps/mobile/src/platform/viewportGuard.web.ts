/**
 * Safari de iOS desplaza la ventana al abrir el teclado y a veces no la restaura al cerrarlo.
 * El `body` tiene `overflow: hidden`, así que cualquier scroll de la ventana es residual: al salir
 * de un campo se vuelve a (0, 0) en el siguiente frame.
 */
let installed: (() => void) | null = null;

function isField(target: EventTarget | null): boolean {
  if (!target || !('tagName' in target)) return false;
  const tag = (target as Element).tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
}

/** Instala el guardián una sola vez (idempotente). Devuelve la función que lo retira. */
export function installViewportGuard(): () => void {
  if (installed) return installed;
  if (typeof window === 'undefined' || typeof document === 'undefined') return () => undefined;

  const onFocusOut = (event: FocusEvent) => {
    if (!isField(event.target)) return;
    window.requestAnimationFrame(() => {
      if (window.scrollY !== 0 || window.scrollX !== 0) window.scrollTo(0, 0);
    });
  };
  document.addEventListener('focusout', onFocusOut);
  const remove = () => {
    document.removeEventListener('focusout', onFocusOut);
    installed = null;
  };
  installed = remove;
  return remove;
}
