// Transporte autenticado hacia la API para los repositorios `api` (Fase 4): peticiones JSON y
// subidas binarias con la renovación de token del `SessionManager`.
import type { SessionManager } from '../auth/sessionManager';
import type { HttpClient, RequestSpec, UploadSpec } from '../http/client';

export interface ApiTransport {
  request<T>(spec: Omit<RequestSpec, 'accessToken'>): Promise<T>;
  upload<T>(spec: Omit<UploadSpec, 'accessToken'>): Promise<T>;
  loadBlob(uri: string): Promise<Blob>;
  /** Ruta de la API o recurso firmado → URL absoluta (base de la API + ruta). */
  absoluteUrl(path: string): string;
}

export function createApiTransport(manager: SessionManager, http: HttpClient): ApiTransport {
  return {
    request: (spec) => manager.authorized(spec),
    upload: (spec) => manager.authorizedUpload(spec),
    loadBlob: (uri) => http.loadBlob(uri),
    absoluteUrl: (path) => http.absoluteUrl(path),
  };
}
