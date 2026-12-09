import type { AuthProvider } from '@/domain/auth/types';

/** El usuario cerró la hoja del proveedor: no es un error que mostrar. */
export class SocialSignInCancelled extends Error {
  constructor() {
    super('social:cancelled');
    this.name = 'SocialSignInCancelled';
  }
}

/** Puerto: obtiene un ID token OIDC del proveedor ligado al nonce que emitió el servidor. */
export interface SocialSignIn {
  /** ¿Hay adaptador nativo utilizable para este proveedor en este cliente? */
  supports(provider: AuthProvider): boolean;
  /**
   * Devuelve el ID token. Lanza `SocialSignInCancelled` si la persona cancela y `AuthError` en
   * cualquier otro fallo.
   */
  getIdToken(provider: AuthProvider, nonce: string): Promise<string>;
}
