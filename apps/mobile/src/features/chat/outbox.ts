// Cola de mensajes propios aún sin confirmar (Fase 9): vive en MEMORIA y por ámbito de cuenta (una
// por repositorio, que se descarta al cambiar de cuenta o cerrar sesión); nunca en el almacenamiento
// local. El `clientMessageId` se genera una vez por mensaje y se repite en los reintentos
// (idempotencia en el servidor). Los envíos de una conversación salen en orden.
import { useSyncExternalStore } from 'react';

import type { ChatRepository } from '@/data/repositories';
import type { PendingMessage } from '@/domain/chat';

const EMPTY: readonly PendingMessage[] = [];

export class Outbox {
  private readonly items = new Map<string, PendingMessage>();
  private readonly snapshots = new Map<string, readonly PendingMessage[]>();
  private readonly listeners = new Set<() => void>();
  /** Cadena de envío por conversación (orden estable). */
  readonly chains = new Map<string, Promise<void>>();

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  /** Instantánea estable (misma referencia mientras no cambie). */
  list(conversationId: string): readonly PendingMessage[] {
    return this.snapshots.get(conversationId) ?? EMPTY;
  }

  get(clientMessageId: string): PendingMessage | undefined {
    return this.items.get(clientMessageId);
  }

  put(message: PendingMessage): void {
    this.items.set(message.clientMessageId, message);
    this.rebuild(message.conversationId);
  }

  update(clientMessageId: string, patch: Partial<PendingMessage>): void {
    const current = this.items.get(clientMessageId);
    if (!current) return;
    this.items.set(clientMessageId, { ...current, ...patch });
    this.rebuild(current.conversationId);
  }

  remove(clientMessageId: string): void {
    const current = this.items.get(clientMessageId);
    if (!current) return;
    this.items.delete(clientMessageId);
    this.rebuild(current.conversationId);
  }

  private rebuild(conversationId: string): void {
    const next = [...this.items.values()]
      .filter((m) => m.conversationId === conversationId)
      .sort((a, b) => a.createdAt.localeCompare(b.createdAt));
    if (next.length === 0) this.snapshots.delete(conversationId);
    else this.snapshots.set(conversationId, next);
    for (const l of [...this.listeners]) l();
  }
}

const outboxes = new WeakMap<ChatRepository, Outbox>();

/** Cola del repositorio (ámbito) actual. */
export function getOutbox(repo: ChatRepository): Outbox {
  let outbox = outboxes.get(repo);
  if (!outbox) {
    outbox = new Outbox();
    outboxes.set(repo, outbox);
  }
  return outbox;
}

export function usePending(
  repo: ChatRepository | undefined,
  conversationId: string,
): readonly PendingMessage[] {
  const outbox = repo ? getOutbox(repo) : null;
  return useSyncExternalStore(
    outbox ? outbox.subscribe : noSubscribe,
    () => outbox?.list(conversationId) ?? EMPTY,
    () => EMPTY,
  );
}

const noSubscribe = () => () => undefined;
