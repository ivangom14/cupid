// Cliente HTTP de la API (Fase 3): fetch con timeout, cabecera de cliente y errores normalizados.
// Nunca registra cuerpos, cabeceras ni tokens.
import { Platform } from 'react-native';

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

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'DELETE';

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
}

interface ProblemBody {
  code?: unknown;
  retryAfterSeconds?: unknown;
}

export class HttpClient {
  private readonly baseUrl: string;
  private readonly timeoutMs: number;
  private readonly fetchImpl: typeof fetch;
  private readonly platform: string;

  constructor(options: HttpClientOptions) {
    this.baseUrl = options.baseUrl.replace(/\/+$/, '');
    this.timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    this.fetchImpl = options.fetchImpl ?? ((...args) => fetch(...args));
    this.platform = options.platform ?? Platform.OS;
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
    if (response.status === 502 || response.status === 503 || response.status === 504) {
      return new AuthError({ kind: 'unavailable' });
    }
    let body: ProblemBody = {};
    try {
      const parsed: unknown = await response.json();
      if (typeof parsed === 'object' && parsed !== null) body = parsed as ProblemBody;
    } catch {
      // Cuerpo no JSON: se informa solo el estado.
    }
    const headerRetry = Number(response.headers.get('Retry-After'));
    const retryAfterSeconds =
      typeof body.retryAfterSeconds === 'number'
        ? body.retryAfterSeconds
        : Number.isFinite(headerRetry) && headerRetry > 0
          ? headerRetry
          : undefined;
    return new AuthError({
      kind: 'api',
      status: response.status,
      code: typeof body.code === 'string' ? (body.code as AuthErrorCode) : 'unknown',
      ...(retryAfterSeconds === undefined ? {} : { retryAfterSeconds }),
    });
  }
}
