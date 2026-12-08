/** Nativo: no hay viewport de navegador que proteger. */
export function installViewportGuard(): () => void {
  return () => undefined;
}
