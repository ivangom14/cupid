// Cliente HTTP de la API (Fase 3): fetch con timeout, cabecera de cliente y errores normalizados.
// Nunca registra cuerpos, cabeceras ni tokens.
import { Platform } from 'react-native';

import type { FieldError } from '@/contracts/api.generated';
import { AuthError, type AuthErrorCode } from '@/domain/auth/types';

export const API_PREFIX = '/api/v1';
const DEFAULT_TIMEOUT_MS = 15_000;
/**
 * Rutas que reciben o envían la cookie HttpOnly del navegador (solo web): toda `/auth/*`, porque
 * login, verificación y OIDC la emiten (sin `credentials: 'include'` el navegador descarta el
 * `Set-Cookie` de una respuesta de otro origen) y refresh/logout la envían. Coincide con el
 * `Path=/api/v1/auth` de la cookie; las rutas `/account/*` nunca la llevan.
 */
const usesCookie = (path: string): boolean => path.startsWith('/auth/');

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export interface RequestSpec {
  method: HttpMethod;
  /** Ruta relativa a `/api/v1`, p. ej. `/auth/login`. */
  path: string;
  body?: unknown;
  accessToken?: string | null;
  timeoutMs?: number;
}

export interface HttpClientOptions {
  baseUrl: string;
  timeoutMs?: number;
  fetchImpl?: typeof fetch;
  /** Plataforma (inyectable en pruebas). */
  platform?: string;
  /** XHR para subidas binarias (inyectable en pruebas). */
  xhrFactory?: () => XMLHttpRequest;
  /** Lee el fichero local como Blob (inyectable en pruebas). */
  readBlob?: (uri: string) => Promise<Blob>;
}

interface ProblemBody {
  code?: unknown;
  retryAfterSeconds?: unknown;
  errors?: unknown;
  currentVersion?: unknown;
  matchId?: unknown;
  field?: unknown;
}

/** Subida binaria (Fase 4): cuerpo = fichero tal cual, con su `Content-Type` real. */
export interface UploadSpec {
  /** Ruta de la API (con o sin `/api/v1`), p. ej. el `uploadPath` de la reserva. */
  path: string;
  /** Fichero local (se lee como Blob) o el Blob ya leído. */
  uri?: string;
  blob?: Blob;
  mimeType: string;
  accessToken?: string | null;
  /** Progreso 0–1 de la transferencia (si el motor lo emite). */
  onProgress?: (fraction: number) => void;
  signal?: AbortSignal;
  timeoutMs?: number;
}

const UPLOAD_TIMEOUT_MS = 120_000;

const isFieldError = (v: unknown): v is FieldError =>
  typeof v === 'object' &&
  v !== null &&
  typeof (v as FieldError).field === 'string' &&
  typeof (v as FieldError).code === 'string';

function problemToError(
  status: number,
  parsed: unknown,
  retryAfterHeader: string | null | undefined,
): AuthError {
  if (status === 502 || status === 503 || status === 504) {
    return new AuthError({ kind: 'unavailable' });
  }
  const body: ProblemBody =
    typeof parsed === 'object' && parsed !== null ? (parsed as ProblemBody) : {};
  const headerRetry = Number(retryAfterHeader);
  const retryAfterSeconds =
    typeof body.retryAfterSeconds === 'number'
      ? body.retryAfterSeconds
      : Number.isFinite(headerRetry) && headerRetry > 0
        ? headerRetry
        : undefined;
  const errors = Array.isArray(body.errors) ? body.errors.filter(isFieldError) : undefined;
  return new AuthError({
    kind: 'api',
    status,
    code: typeof body.code === 'string' ? (body.code as AuthErrorCode) : 'unknown',
    ...(retryAfterSeconds === undefined ? {} : { retryAfterSeconds }),
    ...(errors && errors.length > 0 ? { errors } : {}),
    ...(typeof body.currentVersion === 'number' ? { currentVersion: body.currentVersion } : {}),
    ...(typeof body.matchId === 'string' ? { matchId: body.matchId } : {}),
    ...(typeof body.field === 'string' ? { field: body.field } : {}),
  });
}

export class HttpClient {
  private readonly baseUrl: string;
  private readonly timeoutMs: number;
  private readonly fetchImpl: typeof fetch;
  private readonly platform: string;
  private readonly xhrFactory: () => XMLHttpRequest;
  private readonly readBlob: (uri: string) => Promise<Blob>;

  constructor(options: HttpClientOptions) {
    this.baseUrl = options.baseUrl.replace(/\/+$/, '');
    this.timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    this.fetchImpl = options.fetchImpl ?? ((...args) => fetch(...args));
    this.platform = options.platform ?? Platform.OS;
    this.xhrFactory = options.xhrFactory ?? (() => new XMLHttpRequest());
    this.readBlob = options.readBlob ?? (async (uri) => (await fetch(uri)).blob());
  }

  /** Lee un fichero local como Blob (para conocer su tamaño real y subirlo). */
  loadBlob(uri: string): Promise<Blob> {
    return this.readBlob(uri);
  }

  /** URL absoluta de una ruta de la API o de un recurso firmado (`/api/v1/media/...`). */
  absoluteUrl(path: string): string {
    if (/^https?:\/\//i.test(path)) return path;
    return `${this.baseUrl}${path.startsWith('/api/') ? '' : API_PREFIX}${path}`;
  }

  /** true si la URL es del mismo origen que la API (esquema + host + puerto). */
  private isApiUrl(url: string): boolean {
    const origin = (u: string) => /^(https?:\/\/[^/?#]+)/i.exec(u)?.[1]?.toLowerCase() ?? null;
    const api = origin(this.baseUrl);
    return api !== null && origin(url) === api;
  }

  /**
   * Sube un fichero con `XMLHttpRequest` (único motor con progreso de subida en web y nativo).
   * Cabeceras: `Authorization`, `X-Cupii-Client`, `Content-Type` real. Cancelable y con tiempo
   * máximo. Nunca registra cuerpos ni tokens.
   */
  async upload<T>(spec: UploadSpec): Promise<T> {
    if (spec.signal?.aborted) throw new AuthError({ kind: 'network' });
    const target = this.absoluteUrl(spec.path);
    // Las credenciales solo viajan a la propia API: nunca a otro origen (aunque lo dicte una ruta).
    if (!this.isApiUrl(target)) throw new AuthError({ kind: 'network' });
    let blob: Blob;
    try {
      blob = spec.blob ?? (await this.readBlob(spec.uri ?? ''));
    } catch {
      throw new AuthError({ kind: 'network' });
    }
    return new Promise<T>((resolve, reject) => {
      const xhr = this.xhrFactory();
      let settled = false;
      const finish = (fn: () => void) => {
        if (settled) return;
        settled = true;
        spec.signal?.removeEventListener('abort', onAbort);
        fn();
      };
      const onAbort = () => {
        xhr.abort();
        finish(() => reject(new AuthError({ kind: 'network' })));
      };
      xhr.open('PUT', target);
      xhr.setRequestHeader('Accept', 'application/json, application/problem+json');
      xhr.setRequestHeader('X-Cupii-Client', this.clientType);
      xhr.setRequestHeader('Content-Type', spec.mimeType);
      if (spec.accessToken) xhr.setRequestHeader('Authorization', `Bearer ${spec.accessToken}`);
      xhr.timeout = spec.timeoutMs ?? UPLOAD_TIMEOUT_MS;
      if (spec.onProgress) {
        const report = spec.onProgress;
        xhr.upload.onprogress = (event) => {
          if (event.lengthComputable && event.total > 0) {
            report(Math.min(1, Math.max(0, event.loaded / event.total)));
          }
        };
      }
      xhr.onload = () => {
        let parsed: unknown;
        try {
          parsed = xhr.responseText ? JSON.parse(xhr.responseText) : undefined;
        } catch {
          parsed = undefined;
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          finish(() => resolve(parsed as T));
        } else {
          const retry = xhr.getResponseHeader('Retry-After');
          finish(() => reject(problemToError(xhr.status, parsed, retry)));
        }
      };
      xhr.onerror = () => finish(() => reject(new AuthError({ kind: 'network' })));
      xhr.ontimeout = () => {
        finish(() => reject(new AuthError({ kind: 'timeout' })));
      };
      xhr.onabort = () => finish(() => reject(new AuthError({ kind: 'network' })));
      spec.signal?.addEventListener('abort', onAbort, { once: true });
      xhr.send(blob);
    });
  }

  get clientType(): 'web' | 'native' {
    return this.platform === 'web' ? 'web' : 'native';
  }

  async request<T>(spec: RequestSpec): Promise<T> {
    const headers: Record<string, string> = {
      Accept: 'application/json, application/problem+json',
      'X-Cupii-Client': this.clientType,
    };
    if (spec.body !== undefined) headers['Content-Type'] = 'application/json';
    if (spec.accessToken) headers.Authorization = `Bearer ${spec.accessToken}`;

    const useCookie = this.clientType === 'web' && usesCookie(spec.path);
    const controller = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, spec.timeoutMs ?? this.timeoutMs);

    let response: Response;
    try {
      response = await this.fetchImpl(`${this.baseUrl}${API_PREFIX}${spec.path}`, {
        method: spec.method,
        headers,
        body: spec.body === undefined ? undefined : JSON.stringify(spec.body),
        signal: controller.signal,
        ...(this.clientType === 'web' ? { credentials: useCookie ? 'include' : 'omit' } : {}),
      });
    } catch {
      clearTimeout(timer);
      throw new AuthError({ kind: timedOut ? 'timeout' : 'network' });
    }

    try {
      if (response.ok) {
        if (response.status === 204) return undefined as T;
        return (await response.json()) as T;
      }
      throw await this.toError(response);
    } catch (error) {
      if (error instanceof AuthError) throw error;
      // Cuerpo ilegible o cortado a mitad (red/timeout).
      throw new AuthError({ kind: timedOut ? 'timeout' : 'network' });
    } finally {
      clearTimeout(timer);
    }
  }

  private async toError(response: Response): Promise<AuthError> {
    let parsed: unknown;
    if (response.status !== 502 && response.status !== 503 && response.status !== 504) {
      try {
        parsed = await response.json();
      } catch {
        // Cuerpo no JSON: se informa solo el estado.
      }
    }
    return problemToError(response.status, parsed, response.headers.get('Retry-After'));
  }
}
