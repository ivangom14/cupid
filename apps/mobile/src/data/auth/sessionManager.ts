// Gestor de sesión: guarda los tokens, renueva el acceso con single-flight y reintenta peticiones
// autenticadas como máximo una vez (nunca bucles).
import type { AuthResult, AuthTokens } from '@/contracts/api.generated';
import { AuthError } from '@/domain/auth/types';

import type { HttpClient, RequestSpec, UploadSpec } from '../http/client';
import { createPendingLogoutStore, type PendingLogoutStore, type TokenStore } from './tokenStore';

/** Renovar de forma proactiva si el acceso caduca en menos de este margen. */
export const PROACTIVE_REFRESH_MS = 60_000;
/** Espera antes del único reintento tras `refresh_conflict`. */
export const REFRESH_CONFLICT_RETRY_MS = 300;
const LOGOUT_TIMEOUT_MS = 5_000;

export type SessionEndReason = 'expired' | 'disabled';

export interface SessionManagerOptions {
  now?: () => number;
  sleep?: (ms: number) => Promise<void>;
  /** Marca de cierre pendiente (solo se usa con cookie). */
  pendingLogout?: PendingLogoutStore;
}

export interface LogoutOutcome {
  /** El servidor confirmó el cierre. `false`: solo se ha cerrado en este dispositivo. */
  serverConfirmed: boolean;
}

/**
 * Fallo que no dice nada sobre la sesión (sin red, servidor caído o saturado): no se puede concluir
 * que no la haya.
 */
export function isTransientFailure(error: unknown): boolean {
  if (!(error instanceof AuthError)) return false;
  const f = error.failure;
  if (f.kind !== 'api') return true;
  return f.status >= 500 || f.status === 429 || (f.status === 409 && f.code === 'refresh_conflict');
}

const isApiError = (error: unknown, status: number, code?: string): error is AuthError =>
  error instanceof AuthError &&
  error.failure.kind === 'api' &&
  error.failure.status === status &&
  (code === undefined || error.failure.code === code);

/**
 * 401 que indican que el acceso/sesión ya no vale (no confundir con `invalid_credentials` o
 * `invalid_provider_token`, que son errores de la operación con sesión válida).
 */
const SESSION_REJECTION_CODES: readonly string[] = [
  'token_expired',
  'not_authenticated',
  'session_revoked',
  'session_expired',
  'invalid_refresh_token',
];
const isSessionRejection = (error: unknown): error is AuthError =>
  error instanceof AuthError &&
  error.failure.kind === 'api' &&
  error.failure.status === 401 &&
  SESSION_REJECTION_CODES.includes(error.failure.code);

export class SessionManager {
  private accessToken: string | null = null;
  private accessExpiresAt = 0;
  private inflight: Promise<AuthResult> | null = null;
  /**
   * Generación de la sesión local. Sube al adoptar tokens de un inicio de sesión y al borrarlos:
   * una renovación que empezó en una generación anterior ya no puede guardar tokens, anunciar la
   * cuenta ni cerrar la sesión de la generación actual (cierre de sesión o cambio de cuenta con
   * una renovación en vuelo).
   */
  private epoch = 0;
  private readonly endedListeners = new Set<(reason: SessionEndReason) => void>();
  private readonly refreshedListeners = new Set<(result: AuthResult) => void>();
  private readonly now: () => number;
  private readonly sleep: (ms: number) => Promise<void>;
  private readonly pendingLogout: PendingLogoutStore;
  private flushing: Promise<boolean> | null = null;

  constructor(
    private readonly http: HttpClient,
    private readonly store: TokenStore,
    options: SessionManagerOptions = {},
  ) {
    this.now = options.now ?? Date.now;
    this.sleep = options.sleep ?? ((ms) => new Promise((resolve) => setTimeout(resolve, ms)));
    this.pendingLogout = options.pendingLogout ?? createPendingLogoutStore();
  }

  get usesCookie(): boolean {
    return this.store.usesCookie;
  }

  /** Token de acceso en memoria (solo para pruebas y diagnósticos locales; no persistir). */
  get hasAccessToken(): boolean {
    return this.accessToken !== null;
  }

  onSessionEnded(listener: (reason: SessionEndReason) => void): () => void {
    this.endedListeners.add(listener);
    return () => this.endedListeners.delete(listener);
  }

  onRefreshed(listener: (result: AuthResult) => void): () => void {
    this.refreshedListeners.add(listener);
    return () => this.refreshedListeners.delete(listener);
  }

  /** Adopta los tokens de un inicio de sesión (descarta cualquier renovación en vuelo anterior). */
  async adopt(tokens: AuthTokens): Promise<void> {
    this.newGeneration();
    // La cookie nueva sustituye a la anterior: ya no queda un cierre que reintentar.
    if (this.store.usesCookie) await this.pendingLogout.clear();
    await this.applyTokens(tokens);
  }

  /** Borra tokens (memoria y almacén seguro) y descarta cualquier renovación en vuelo. */
  async clear(): Promise<void> {
    this.newGeneration();
    this.accessToken = null;
    this.accessExpiresAt = 0;
    await this.store.clear();
  }

  private newGeneration(): void {
    this.epoch += 1;
    this.inflight = null;
  }

  private async applyTokens(tokens: AuthTokens): Promise<void> {
    this.accessToken = tokens.accessToken;
    this.accessExpiresAt = Date.parse(tokens.accessTokenExpiresAt);
    if (tokens.refreshToken && !this.store.usesCookie) {
      await this.store.setRefreshToken(tokens.refreshToken);
    }
  }

  /** Restaura la sesión al arrancar. `null` si no hay nada guardado (nativo) sin llamar a la red. */
  async restore(): Promise<AuthResult | null> {
    if (this.store.usesCookie && (await this.pendingLogout.get())) {
      // Se cerró sesión sin avisar al servidor: nunca se vuelve a entrar en silencio.
      await this.flushPendingLogout();
      return null;
    }
    if (!this.store.usesCookie && !(await this.store.getRefreshToken())) return null;
    return this.refresh();
  }

  /** Renovación con single-flight: llamadas concurrentes comparten una sola petición. */
  refresh(): Promise<AuthResult> {
    if (!this.inflight) {
      const promise: Promise<AuthResult> = this.doRefresh(0, this.epoch).finally(() => {
        if (this.inflight === promise) this.inflight = null;
      });
      this.inflight = promise;
    }
    return this.inflight;
  }

  /**
   * Token de acceso vigente para el primer frame del WebSocket del chat (nunca en URL ni en
   * almacenamiento). Renueva si está a punto de caducar o si `force` (tras un cierre 4401).
   * `null` si no hay sesión; si la renovación falla, lanza el `AuthError`.
   */
  async freshAccessToken(options: { force?: boolean } = {}): Promise<string | null> {
    if (options.force && (this.accessToken || this.store.usesCookie)) await this.refresh();
    else await this.ensureFresh();
    return this.accessToken;
  }

  /** Petición autenticada: renueva antes si procede y reintenta una vez ante `token_expired`. */
  authorized<T>(spec: Omit<RequestSpec, 'accessToken'>): Promise<T> {
    return this.withAccess((accessToken) => this.http.request<T>({ ...spec, accessToken }));
  }

  /** Subida binaria autenticada (misma renovación y reintento único que `authorized`). */
  authorizedUpload<T>(spec: Omit<UploadSpec, 'accessToken'>): Promise<T> {
    return this.withAccess((accessToken) => this.http.upload<T>({ ...spec, accessToken }));
  }

  private async withAccess<T>(call: (accessToken: string) => Promise<T>): Promise<T> {
    await this.ensureFresh();
    const used = this.accessToken;
    if (!used) throw new AuthError({ kind: 'api', status: 401, code: 'not_authenticated' });
    try {
      return await call(used);
    } catch (error) {
      if (!isSessionRejection(error)) throw error;
      // Si otra petición ya renovó mientras esta volaba, basta con reintentar con el token nuevo.
      // Si la renovación falla con 401 cierra la sesión local (expired) y propaga ese error.
      if (this.accessToken === used) await this.refresh();
      const next = this.accessToken;
      if (!next) throw error;
      // Un solo reintento: si vuelve a rechazarla por sesión, se cierra la sesión local.
      try {
        return await call(next);
      } catch (retryError) {
        if (isSessionRejection(retryError) && !isApiError(retryError, 401, 'token_expired')) {
          await this.end('expired');
        }
        throw retryError;
      }
    }
  }

  /** ¿Queda (solo web) un cierre de sesión que el servidor aún no ha recibido? */
  hasPendingLogout(): Promise<boolean> {
    return this.store.usesCookie ? this.pendingLogout.get() : Promise.resolve(false);
  }

  /**
   * Web: deja constancia de que se quiere cerrar la sesión ANTES de cualquier llamada de red, para
   * que una recarga a mitad no vuelva a entrar. No afecta a la sesión ya cargada en memoria.
   */
  async beginLogout(): Promise<void> {
    if (this.store.usesCookie) await this.pendingLogout.set();
  }

  /** Reintenta el cierre pendiente. `true` si ya no queda ninguno. Nunca lanza. */
  flushPendingLogout(): Promise<boolean> {
    if (!this.flushing) {
      this.flushing = this.doFlush().finally(() => {
        this.flushing = null;
      });
    }
    return this.flushing;
  }

  /** Espera a un reintento de cierre en vuelo (antes de iniciar sesión: borraría la cookie nueva). */
  async settlePendingLogout(): Promise<void> {
    await this.flushing;
  }

  private async doFlush(): Promise<boolean> {
    if (!(await this.hasPendingLogout())) return true;
    if (!(await this.sendLogout(null, null))) return false;
    await this.pendingLogout.clear();
    return true;
  }

  private async sendLogout(
    refreshToken: string | null,
    accessToken: string | null,
  ): Promise<boolean> {
    try {
      await this.http.request<void>({
        method: 'POST',
        path: '/auth/logout',
        body: { refreshToken },
        accessToken,
        timeoutMs: LOGOUT_TIMEOUT_MS,
      });
      return true;
    } catch (error) {
      // Un 401 significa que no queda sesión que cerrar.
      return isApiError(error, 401);
    }
  }

  /**
   * Cierra la sesión: borra primero los tokens locales y después avisa al servidor. Nunca lanza.
   * En web la cookie `HttpOnly` solo la borra el servidor: si no responde, queda la marca pendiente.
   */
  async logout(): Promise<LogoutOutcome> {
    const refreshToken = await this.store.getRefreshToken();
    const accessToken = this.accessToken;
    await this.beginLogout();
    await this.clear();
    const serverConfirmed = await this.sendLogout(refreshToken, accessToken);
    if (serverConfirmed && this.store.usesCookie) await this.pendingLogout.clear();
    return { serverConfirmed };
  }

  private async ensureFresh(): Promise<void> {
    const stale = !this.accessToken || this.accessExpiresAt - this.now() < PROACTIVE_REFRESH_MS;
    if (!stale) return;
    if (!this.store.usesCookie && !(await this.store.getRefreshToken())) return;
    try {
      await this.refresh();
    } catch (error) {
      const stillValid = this.accessToken !== null && this.accessExpiresAt > this.now();
      if (!stillValid || isApiError(error, 401) || isApiError(error, 403, 'account_disabled')) {
        throw error;
      }
      // Fallo transitorio con el acceso aún válido: se sigue con él.
    }
  }

  private superseded(): AuthError {
    return new AuthError({ kind: 'api', status: 401, code: 'not_authenticated' });
  }

  private async doRefresh(attempt: number, epoch: number): Promise<AuthResult> {
    // Sin acceso en memoria y con un cierre pendiente, renovar sería volver a entrar sin querer.
    if (this.store.usesCookie && this.accessToken === null && (await this.pendingLogout.get())) {
      if (!(await this.flushPendingLogout())) throw new AuthError({ kind: 'network' });
      throw this.superseded();
    }
    const refreshToken = await this.store.getRefreshToken();
    if (this.epoch !== epoch) throw this.superseded();
    if (!this.store.usesCookie && !refreshToken) {
      await this.end('expired');
      throw new AuthError({ kind: 'api', status: 401, code: 'invalid_refresh_token' });
    }
    let result: AuthResult;
    try {
      result = await this.http.request<AuthResult>({
        method: 'POST',
        path: '/auth/refresh',
        body: { refreshToken },
      });
    } catch (error) {
      // Cerró sesión o entró otra cuenta mientras tanto: este resultado ya no es de nadie.
      if (this.epoch !== epoch) throw this.superseded();
      if (isApiError(error, 409, 'refresh_conflict') && attempt === 0) {
        await this.sleep(REFRESH_CONFLICT_RETRY_MS);
        return this.doRefresh(1, epoch);
      }
      if (isApiError(error, 401)) await this.end('expired');
      else if (isApiError(error, 403, 'account_disabled')) await this.end('disabled');
      throw error;
    }
    if (this.epoch !== epoch) throw this.superseded();
    await this.applyTokens(result.tokens);
    for (const listener of this.refreshedListeners) listener(result);
    return result;
  }

  private async end(reason: SessionEndReason): Promise<void> {
    await this.clear();
    for (const listener of this.endedListeners) listener(reason);
  }
}
