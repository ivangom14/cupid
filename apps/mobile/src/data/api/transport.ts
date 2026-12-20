// Transporte autenticado hacia la API para los repositorios `api` (Fase 4): peticiones JSON y
// subidas binarias con la renovación de token del `SessionManager`.
import { AuthError } from '@/domain/auth/types';

import type { SessionManager } from '../auth/sessionManager';
import type { HttpClient, RequestSpec, UploadSpec } from '../http/client';

/** Señal de seguridad del servidor (Fase 8): cuenta suspendida o capacidad restringida. */
export type SafetySignal = 'suspended' | 'restricted';

export interface ApiTransport {
  request<T>(spec: Omit<RequestSpec, 'accessToken'>): Promise<T>;
  upload<T>(spec: Omit<UploadSpec, 'accessToken'>): Promise<T>;
  loadBlob(uri: string): Promise<Blob>;
  /** Ruta de la API o recurso firmado → URL absoluta (base de la API + ruta). */
  absoluteUrl(path: string): string;
  /** Token de acceso vigente para el WebSocket del chat (Fase 9); ver `SessionManager.freshAccessToken`. */
  freshAccessToken?(options?: { force?: boolean }): Promise<string | null>;
  /**
   * Avisa cuando CUALQUIER petición recibe 403 `account_suspended` / `capability_restricted`, para
   * que la app muestre el estado real (pantalla de cuenta suspendida o aviso genérico).
   */
  subscribeSafety?(listener: (signal: SafetySignal) => void): () => void;
}

function signalOf(error: unknown): SafetySignal | null {
  if (
    !(error instanceof AuthError) ||
    error.failure.kind !== 'api' ||
    error.failure.status !== 403
  ) {
    return null;
  }
  const code = error.failure.code as string;
  if (code === 'account_suspended') return 'suspended';
  if (code === 'capability_restricted') return 'restricted';
  return null;
}

export function createApiTransport(manager: SessionManager, http: HttpClient): ApiTransport {
  const listeners = new Set<(signal: SafetySignal) => void>();
  const observe = async <T>(work: Promise<T>): Promise<T> => {
    try {
      return await work;
    } catch (error) {
      const signal = signalOf(error);
      if (signal) for (const listener of [...listeners]) listener(signal);
      throw error;
    }
  };
  return {
    request: (spec) => observe(manager.authorized(spec)),
    upload: (spec) => observe(manager.authorizedUpload(spec)),
    loadBlob: (uri) => http.loadBlob(uri),
    absoluteUrl: (path) => http.absoluteUrl(path),
    freshAccessToken: (options) => manager.freshAccessToken(options),
    subscribeSafety: (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}
