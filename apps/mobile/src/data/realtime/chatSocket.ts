// Cliente WebSocket del chat (Fase 9, contrato §5). Solo es un AVISO: la verdad es PostgreSQL y la app
// sigue funcionando por HTTP si el socket cae. El token va en el PRIMER frame (nunca en la URL ni en
// almacenamiento). Reconexión con espera exponencial con jitter y límite; códigos de cierre del contrato.
import { CLOSE, parseServerFrame, type ChatClientFrame, type ChatServerFrame } from './frames';
import { isTransientFailure } from '../auth/sessionManager';

export type ChatSocketState =
  /** Sin uso (nadie lo necesita) o detenido a propósito. */
  | 'stopped'
  /** Abriendo / autenticando. */
  | 'connecting'
  | 'open'
  /** Caído, esperando para reintentar. */
  | 'backoff'
  /** En segundo plano. */
  | 'paused'
  /** Parado hasta cambiar algo: 4403 (estado de seguridad), 4409 (sustituido) o sin token / límite alcanzado. */
  | 'halted';

export type HaltReason = 'forbidden' | 'replaced' | 'unauthenticated' | 'gave_up';

/** Mínimo de `WebSocket` que usa el cliente (facilita las pruebas). */
export interface WebSocketLike {
  onopen: ((event: unknown) => void) | null;
  onmessage: ((event: { data: unknown }) => void) | null;
  onclose: ((event: { code: number }) => void) | null;
  onerror: ((event: unknown) => void) | null;
  send(data: string): void;
  close(code?: number): void;
}

export interface ChatSocketOptions {
  /** URL `ws(s)://…/api/v1/chat/socket` (sin credenciales). */
  url: string;
  /** Token de acceso vigente. `force` renueva aunque no esté a punto de caducar. Devuelve `null` si no hay sesión. */
  getToken(options?: { force?: boolean }): Promise<string | null>;
  onFrame(frame: ChatServerFrame): void;
  onState?(state: ChatSocketState, reason?: HaltReason): void;
  /** El socket queda autenticado (primera vez y tras cada reconexión). */
  onReady?(): void;
  createSocket?(url: string): WebSocketLike;
  random?(): number;
  setTimer?(fn: () => void, ms: number): unknown;
  clearTimer?(handle: unknown): void;
  now?(): number;
}

export const PING_EVERY_MS = 25_000;
export const IDLE_LIMIT_MS = 75_000;
export const BACKOFF_BASE_MS = 1_000;
export const BACKOFF_MAX_MS = 30_000;
/** Intentos seguidos sin llegar a `ready` antes de rendirse (se retoma al volver a primer plano). */
export const MAX_ATTEMPTS = 12;

/** Espera antes del intento `attempt` (0, 1, 2…): exponencial con jitter completo-parcial, tope 30 s. */
export function backoffDelay(attempt: number, random: () => number): number {
  const ceiling = Math.min(BACKOFF_MAX_MS, BACKOFF_BASE_MS * 2 ** attempt);
  return Math.round(ceiling / 2 + (random() * ceiling) / 2);
}

/** `https://x/api/v1` → `wss://x/api/v1`; `http` → `ws`. */
export function toWebSocketUrl(httpUrl: string): string {
  return httpUrl.replace(/^http(s?):/i, (_m, s: string) => `ws${s}:`);
}

export class ChatSocket {
  private ws: WebSocketLike | null = null;
  private state: ChatSocketState = 'stopped';
  private wanted = false;
  private foreground = true;
  private attempts = 0;
  /** `4401` seguidos sin llegar a `ready`. */
  private authFailures = 0;
  private retryTimer: unknown = null;
  private pingTimer: unknown = null;
  private lastRx = 0;
  /** Cada conexión tiene un número; las respuestas tardías de una anterior se ignoran. */
  private generation = 0;
  private readonly random: () => number;
  private readonly setTimer: (fn: () => void, ms: number) => unknown;
  private readonly clearTimer: (handle: unknown) => void;
  private readonly now: () => number;

  constructor(private readonly options: ChatSocketOptions) {
    this.random = options.random ?? Math.random;
    this.setTimer = options.setTimer ?? ((fn, ms) => setTimeout(fn, ms));
    this.clearTimer =
      options.clearTimer ?? ((h) => clearTimeout(h as ReturnType<typeof setTimeout>));
    this.now = options.now ?? Date.now;
  }

  getState(): ChatSocketState {
    return this.state;
  }

  /** Alguien necesita el socket: lo abre si la app está en primer plano. */
  start(): void {
    if (this.wanted) return;
    this.wanted = true;
    this.attempts = 0;
    this.authFailures = 0;
    if (this.foreground) this.connect();
    else this.setState('paused');
  }

  /** Ya nadie lo necesita, cierre de sesión o cambio de cuenta. Nunca reconecta por sí solo. */
  stop(): void {
    this.wanted = false;
    this.teardown(1000);
    this.setState('stopped');
  }

  /** Primer plano / segundo plano (AppState en nativo, `visibilityState` en web). */
  setForeground(active: boolean): void {
    if (this.foreground === active) return;
    this.foreground = active;
    if (!this.wanted) return;
    if (!active) {
      this.teardown(1000);
      this.setState('paused');
    } else {
      // Al volver se reintenta desde cero (también si se había rendido o lo sustituyó otro socket).
      this.attempts = 0;
      this.authFailures = 0;
      this.connect();
    }
  }

  /** Reintento manual inmediato (p. ej. «Reconectar»). */
  reconnectNow(): void {
    if (!this.wanted || !this.foreground) return;
    this.attempts = 0;
    this.authFailures = 0;
    this.connect();
  }

  /** Envía un frame si está abierto (`ping`, etc.). */
  send(frame: ChatClientFrame): boolean {
    if (this.state !== 'open' || !this.ws) return false;
    this.ws.send(JSON.stringify(frame));
    return true;
  }

  // --- internos

  private setState(next: ChatSocketState, reason?: HaltReason): void {
    this.state = next;
    this.options.onState?.(next, reason);
  }

  private clearTimers(): void {
    if (this.retryTimer !== null) this.clearTimer(this.retryTimer);
    if (this.pingTimer !== null) this.clearTimer(this.pingTimer);
    this.retryTimer = null;
    this.pingTimer = null;
  }

  private teardown(code: number): void {
    this.generation += 1;
    this.clearTimers();
    const ws = this.ws;
    this.ws = null;
    if (ws) {
      ws.onopen = ws.onmessage = ws.onclose = ws.onerror = null;
      try {
        ws.close(code);
      } catch {
        // ya cerrado
      }
    }
  }

  private connect(): void {
    this.teardown(1000);
    const generation = this.generation;
    this.setState('connecting');
    void this.open(generation);
  }

  private async open(generation: number, force = false): Promise<void> {
    let token: string | null;
    try {
      token = await this.options.getToken(force ? { force: true } : undefined);
    } catch (error) {
      if (generation !== this.generation) return;
      // Sin red se reintenta; si la renovación se rechaza (sesión caducada o revocada) se para y el
      // cierre de sesión lo gestiona la app.
      if (isTransientFailure(error)) this.scheduleRetry();
      else this.halt('unauthenticated');
      return;
    }
    if (generation !== this.generation) return;
    if (!token) return this.halt('unauthenticated');
    const create = this.options.createSocket ?? ((url) => new WebSocket(url) as WebSocketLike);
    const ws = create(this.options.url);
    this.ws = ws;
    ws.onopen = () => {
      if (generation !== this.generation) return;
      this.lastRx = this.now();
      ws.send(JSON.stringify({ type: 'auth', token } satisfies ChatClientFrame));
    };
    ws.onmessage = (event) => {
      if (generation !== this.generation) return;
      this.lastRx = this.now();
      const frame = parseServerFrame(event.data);
      if (!frame) return;
      if (frame.type === 'ready') {
        this.attempts = 0;
        this.authFailures = 0;
        this.setState('open');
        this.schedulePing(generation);
        this.options.onReady?.();
        return;
      }
      if (frame.type === 'pong') return;
      this.options.onFrame(frame);
    };
    ws.onerror = () => {
      // El cierre llega por `onclose`.
    };
    ws.onclose = (event) => {
      if (generation !== this.generation) return;
      this.ws = null;
      this.clearTimers();
      this.handleClose(event.code);
    };
  }

  private schedulePing(generation: number): void {
    this.pingTimer = this.setTimer(() => {
      if (generation !== this.generation) return;
      if (this.now() - this.lastRx > IDLE_LIMIT_MS) {
        // El servidor ya no contesta: se cierra y se reconecta.
        this.teardown(1000);
        this.scheduleRetry();
        return;
      }
      this.send({ type: 'ping' });
      this.schedulePing(generation);
    }, PING_EVERY_MS);
  }

  private halt(reason: HaltReason): void {
    this.teardown(1000);
    this.setState('halted', reason);
  }

  private handleClose(code: number): void {
    if (!this.wanted) return this.setState('stopped');
    if (code === CLOSE.forbidden) return this.halt('forbidden');
    if (code === CLOSE.replaced) return this.halt('replaced');
    if (code === CLOSE.unauthenticated) {
      // Una vez se renueva el token y se reconecta; si vuelve a rechazarlo, se para.
      this.authFailures += 1;
      if (this.authFailures > 1) return this.halt('unauthenticated');
      const generation = this.generation;
      this.setState('connecting');
      void this.open(generation, true);
      return;
    }
    // 4408 / 4400 / 4429 / 1009 / 1001 / caída de red: espera con jitter.
    this.scheduleRetry();
  }

  private scheduleRetry(): void {
    if (!this.wanted) return;
    if (!this.foreground) return this.setState('paused');
    if (this.attempts >= MAX_ATTEMPTS) return this.halt('gave_up');
    const delay = backoffDelay(this.attempts, this.random);
    this.attempts += 1;
    this.setState('backoff');
    const generation = this.generation;
    this.retryTimer = this.setTimer(() => {
      if (generation !== this.generation || !this.wanted) return;
      this.retryTimer = null;
      this.connect();
    }, delay);
  }
}
