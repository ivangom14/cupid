// Frames del WebSocket del chat (`/api/v1/chat/socket`, contrato §5 de la Fase 9). Los tipos son los del
// contrato generado (`ChatClientFrame` / `ChatServerFrame`): la fuente de verdad es Python (`make contracts`).
import type { ChatClientFrame, ChatServerFrame } from '@/contracts/api.generated';

export type { ChatClientFrame, ChatServerFrame };

/** Cierres propios del contrato §5. */
export const CLOSE = {
  protocol: 4400,
  unauthenticated: 4401,
  forbidden: 4403,
  authTimeout: 4408,
  replaced: 4409,
  tooMany: 4429,
  tooBig: 1009,
  going: 1001,
} as const;

const SERVER_TYPES = [
  'ready',
  'pong',
  'ack',
  'message.created',
  'conversation.read',
  'conversation.changed',
  'error',
];

/** Interpreta un frame del servidor; `null` si no es JSON o no es de un tipo conocido (se ignora). */
export function parseServerFrame(raw: unknown): ChatServerFrame | null {
  if (typeof raw !== 'string') return null;
  try {
    const value = JSON.parse(raw) as { type?: unknown };
    if (typeof value !== 'object' || value === null || typeof value.type !== 'string') return null;
    return SERVER_TYPES.includes(value.type) ? (value as ChatServerFrame) : null;
  } catch {
    return null;
  }
}
