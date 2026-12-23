// Fachada del tiempo real del chat para la app: cuenta usos (el primero abre el socket, el último lo
// cierra), reenvía frames/estado/`ready` a los suscriptores y se apaga con `dispose` (cierre de
// sesión o cambio de cuenta). Solo es un aviso: la verdad es PostgreSQL.
import {
  ChatSocket,
  toWebSocketUrl,
  type ChatSocketOptions,
  type ChatSocketState,
  type HaltReason,
} from './chatSocket';
import type { ChatServerFrame } from './frames';

export type ChatRealtimeEvent =
  | { kind: 'frame'; frame: ChatServerFrame }
  | { kind: 'state'; state: ChatSocketState; reason?: HaltReason }
  /** Socket autenticado (también tras cada reconexión): hay que recuperar lo perdido por HTTP. */
  | { kind: 'ready' };

export interface ChatRealtime {
  /** Cuenta un uso; devuelve cómo soltarlo. El primer uso abre el socket y el último lo cierra. */
  acquire(): () => void;
  subscribe(listener: (event: ChatRealtimeEvent) => void): () => void;
  getState(): ChatSocketState;
  /** Primer plano / segundo plano. */
  setForeground(active: boolean): void;
  reconnectNow(): void;
}

export interface ChatRealtimeDeps {
  /** URL absoluta HTTP(S) de `/chat/socket` (se convierte a `ws(s)`). */
  httpUrl: string;
  getToken: ChatSocketOptions['getToken'];
  socketOptions?: Partial<
    Pick<ChatSocketOptions, 'createSocket' | 'random' | 'setTimer' | 'clearTimer' | 'now'>
  >;
}

export function createChatRealtime(deps: ChatRealtimeDeps): ChatRealtime & { dispose(): void } {
  const listeners = new Set<(event: ChatRealtimeEvent) => void>();
  const emit = (event: ChatRealtimeEvent) => {
    for (const l of [...listeners]) l(event);
  };
  let uses = 0;
  let disposed = false;
  let foreground = true;
  const socket = new ChatSocket({
    url: toWebSocketUrl(deps.httpUrl),
    getToken: deps.getToken,
    onFrame: (frame) => emit({ kind: 'frame', frame }),
    onState: (state, reason) => emit({ kind: 'state', state, ...(reason ? { reason } : {}) }),
    onReady: () => emit({ kind: 'ready' }),
    ...deps.socketOptions,
  });
  socket.setForeground(foreground);
  return {
    acquire() {
      if (disposed) return () => undefined;
      uses += 1;
      if (uses === 1) socket.start();
      let released = false;
      return () => {
        if (released) return;
        released = true;
        uses -= 1;
        if (uses === 0) socket.stop();
      };
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getState: () => socket.getState(),
    setForeground(active) {
      foreground = active;
      socket.setForeground(active);
    },
    reconnectNow: () => socket.reconnectNow(),
    dispose() {
      disposed = true;
      uses = 0;
      // Primero se sueltan los suscriptores: `dispose` se llama durante el render del proveedor de
      // datos (cambio de ámbito o cierre de sesión) y avisar ahí del estado `stopped` actualizaría
      // otros componentes en mitad del render (aviso «Cannot update a component while rendering»).
      // El árbol pasa a los repositorios nuevos; nadie necesita ese último aviso.
      listeners.clear();
      socket.stop();
    },
  };
}
