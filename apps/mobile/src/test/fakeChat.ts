// Servidor falso en memoria de la Fase 9 (chat) sobre `fakeApi` + un WebSocket falso. Cumple el
// contrato §4/§5: `seq` sin huecos, idempotencia por `clientMessageId`, lectura monótona, 404/410 sin
// motivo. No inventa reglas: las mínimas para probar la app.
import type { ChatMessage } from '@/data/api/chatContract';
import type { WebSocketLike } from '@/data/realtime/chatSocket';
import type { ChatServerFrame } from '@/data/realtime/frames';

import { UNHANDLED, apiError, type FakeApi, NOW } from './fakeApi';

export interface FakeConv {
  id: string;
  name: string;
  /** Mensajes en orden de `seq`; `mine` = enviado por la persona usuaria. */
  messages: {
    id: string;
    seq: number;
    mine: boolean;
    body: string;
    at: string;
    cid: string | null;
  }[];
  myRead: number;
  otherRead: number;
  lastActivityAt: string;
  gone?: 'unavailable' | 'notfound';
}

export interface FakeChat {
  convs: FakeConv[];
  sendCalls: { id: string; clientMessageId: string; body: string }[];
  readCalls: { id: string; upToSeq: number }[];
  messageQueries: { id: string; query: string }[];
  /** Los próximos N envíos fallan con este error. */
  failSends: unknown[];
  /** Mensaje de la OTRA persona (sube contadores). */
  incoming(id: string, body: string, at?: string): FakeConv['messages'][number];
}

export function fakeConv(id: string, name: string, over: Partial<FakeConv> = {}): FakeConv {
  return {
    id,
    name,
    messages: [],
    myRead: 0,
    otherRead: 0,
    lastActivityAt: NOW,
    ...over,
  };
}

export function msg(
  seq: number,
  mine: boolean,
  body: string,
  at: string = NOW,
  cid: string | null = null,
): FakeConv['messages'][number] {
  return { id: `msg-${seq}`, seq, mine, body, at, cid: mine ? cid : null };
}

export function installFakeChat(api: FakeApi, init: { convs?: FakeConv[] } = {}): FakeChat {
  const state: FakeChat = {
    convs: init.convs ?? [],
    sendCalls: [],
    readCalls: [],
    messageQueries: [],
    failSends: [],
    incoming(id, body, at = new Date().toISOString()) {
      const c = find(id);
      const m = msg(c.messages.length + 1, false, body, at);
      c.messages.push(m);
      c.lastActivityAt = at;
      return m;
    },
  };
  const find = (id: string): FakeConv => {
    const c = state.convs.find((x) => x.id === id);
    if (!c || c.gone === 'notfound') throw apiError(404, 'conversation_not_found');
    if (c.gone === 'unavailable') throw apiError(410, 'conversation_unavailable');
    return c;
  };
  const unread = (c: FakeConv) => c.messages.filter((m) => !m.mine && m.seq > c.myRead).length;
  const wire = (c: FakeConv, m: FakeConv['messages'][number]): ChatMessage => ({
    id: m.id,
    conversationId: c.id,
    seq: m.seq,
    sentByMe: m.mine,
    body: m.body,
    createdAt: m.at,
    clientMessageId: m.cid,
  });
  const person = (c: FakeConv) => ({
    firstName: c.name,
    age: 31,
    photo: {
      crop: null,
      height: 1280,
      position: 0,
      urls: {
        full: `/api/v1/media/connections/matches/${c.id}/other/0/full?exp=1&sig=a`,
        thumb: `/api/v1/media/connections/matches/${c.id}/other/0/thumb?exp=1&sig=a`,
      },
      width: 960,
    },
  });
  const previous = api.extra;

  api.extra = (method, path, body) => {
    if (!path.startsWith('/conversations'))
      return previous ? previous(method, path, body) : UNHANDLED;
    const [route, query = ''] = path.split('?');
    const params = new URLSearchParams(query);
    if (method === 'GET' && route === '/conversations') {
      const items = state.convs
        .filter((c) => !c.gone)
        .sort((a, b) => b.lastActivityAt.localeCompare(a.lastActivityAt))
        .map((c) => {
          const last = c.messages[c.messages.length - 1];
          return {
            id: c.id,
            lastActivityAt: c.lastActivityAt,
            lastMessage: last
              ? { preview: last.body, sentByMe: last.mine, createdAt: last.at, seq: last.seq }
              : null,
            mediaExpiresAt: new Date(Date.now() + 600_000).toISOString(),
            person: person(c),
            unreadCount: unread(c),
          };
        });
      return { items, nextCursor: null };
    }
    if (method === 'GET' && route === '/conversations/summary') {
      const open = state.convs.filter((c) => !c.gone);
      return {
        unreadConversations: open.filter((c) => unread(c) > 0).length,
        unreadMessages: open.reduce((n, c) => n + unread(c), 0),
      };
    }
    const m = /^\/conversations\/([^/]+)(?:\/(messages|read))?$/.exec(route!);
    if (!m) return UNHANDLED;
    const id = decodeURIComponent(m[1]!);
    const c = find(id);
    if (method === 'GET' && !m[2]) {
      return {
        createdAt: NOW,
        id: c.id,
        lastSeq: c.messages.length,
        mediaExpiresAt: new Date(Date.now() + 600_000).toISOString(),
        myReadSeq: c.myRead,
        otherReadSeq: c.otherRead,
        person: person(c),
        status: 'active',
        unreadCount: unread(c),
      };
    }
    if (method === 'GET' && m[2] === 'messages') {
      state.messageQueries.push({ id, query });
      const limit = Number(params.get('limit') ?? 30);
      const before = params.get('before');
      const after = params.get('after');
      let list = c.messages;
      let hasMore: boolean;
      if (after !== null) {
        list = list.filter((x) => x.seq > Number(after));
        hasMore = list.length > limit;
        list = list.slice(0, limit);
      } else {
        if (before !== null) list = list.filter((x) => x.seq < Number(before));
        hasMore = list.length > limit;
        list = list.slice(Math.max(0, list.length - limit));
      }
      return { items: list.map((x) => wire(c, x)), hasMore };
    }
    if (method === 'POST' && m[2] === 'messages') {
      const req = body as { clientMessageId: string; body: string };
      state.sendCalls.push({ id, ...req });
      const failure = state.failSends.shift();
      if (failure) throw failure;
      const known = c.messages.find((x) => x.cid === req.clientMessageId);
      if (known) return { message: wire(c, known), replayed: true };
      const created = msg(
        c.messages.length + 1,
        true,
        req.body.trim(),
        new Date().toISOString(),
        req.clientMessageId,
      );
      c.messages.push(created);
      c.lastActivityAt = created.at;
      return { message: wire(c, created), replayed: false };
    }
    if (method === 'POST' && m[2] === 'read') {
      const req = body as { upToSeq: number };
      state.readCalls.push({ id, upToSeq: req.upToSeq });
      c.myRead = Math.min(Math.max(c.myRead, req.upToSeq), c.messages.length);
      return { myReadSeq: c.myRead, unreadCount: unread(c) };
    }
    return UNHANDLED;
  };
  return state;
}

/** WebSocket falso: guarda lo enviado y deja al test abrir, responder y cerrar. */
export class FakeWebSocket implements WebSocketLike {
  static instances: FakeWebSocket[] = [];
  static reset() {
    FakeWebSocket.instances = [];
  }
  static get last(): FakeWebSocket {
    return FakeWebSocket.instances[FakeWebSocket.instances.length - 1]!;
  }
  onopen: ((event: unknown) => void) | null = null;
  onmessage: ((event: { data: unknown }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;
  onerror: ((event: unknown) => void) | null = null;
  sent: string[] = [];
  closedWith: number | null = null;
  constructor(readonly url: string) {
    FakeWebSocket.instances.push(this);
  }
  send(data: string) {
    this.sent.push(data);
  }
  close(code?: number) {
    this.closedWith = code ?? 1000;
  }
  /** El servidor acepta la conexión. */
  open() {
    this.onopen?.({});
  }
  frames(): { type: string; [k: string]: unknown }[] {
    return this.sent.map((s) => JSON.parse(s) as { type: string });
  }
  serverSend(frame: ChatServerFrame) {
    this.onmessage?.({ data: JSON.stringify(frame) });
  }
  /** Abre y completa la autenticación (`ready`). */
  ready() {
    this.open();
    this.serverSend({ type: 'ready', heartbeatSeconds: 25, policyVersion: 'chat-1' });
  }
  serverClose(code: number) {
    this.onclose?.({ code });
  }
}

/** Temporizadores controlados a mano (sin depender de los falsos de Jest). */
export function manualTimers() {
  let nextId = 1;
  const pending = new Map<number, { at: number; fn: () => void }>();
  let now = 0;
  return {
    now: () => now,
    setTimer: (fn: () => void, ms: number) => {
      const id = nextId++;
      pending.set(id, { at: now + ms, fn });
      return id;
    },
    clearTimer: (h: unknown) => void pending.delete(h as number),
    /** Avanza el reloj y ejecuta lo vencido en orden. */
    advance(ms: number) {
      const target = now + ms;
      for (;;) {
        const due = [...pending.entries()]
          .filter(([, t]) => t.at <= target)
          .sort((a, b) => a[1].at - b[1].at)[0];
        if (!due) break;
        pending.delete(due[0]);
        now = due[1].at;
        due[1].fn();
      }
      now = target;
    },
    count: () => pending.size,
    delays: () => [...pending.values()].map((t) => t.at - now),
  };
}
