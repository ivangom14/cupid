import { AuthError } from '@/domain/auth/types';
import { FakeWebSocket, manualTimers } from '@/test/fakeChat';

import {
  BACKOFF_MAX_MS,
  ChatSocket,
  MAX_ATTEMPTS,
  PING_EVERY_MS,
  backoffDelay,
  toWebSocketUrl,
  type ChatSocketState,
} from './chatSocket';
import type { ChatServerFrame } from './frames';
import { parseServerFrame } from './frames';

const flush = () => new Promise<void>((resolve) => setTimeout(resolve, 0));

function setup(opts: { token?: () => Promise<string | null>; random?: () => number } = {}) {
  FakeWebSocket.reset();
  const timers = manualTimers();
  const frames: ChatServerFrame[] = [];
  const states: ChatSocketState[] = [];
  const reasons: (string | undefined)[] = [];
  let readies = 0;
  const getToken = jest.fn(opts.token ?? (() => Promise.resolve('tok-1')));
  const socket = new ChatSocket({
    url: 'wss://api.example.test/api/v1/chat/socket',
    getToken,
    onFrame: (f) => frames.push(f),
    onState: (s, r) => {
      states.push(s);
      reasons.push(r);
    },
    onReady: () => (readies += 1),
    createSocket: (url) => new FakeWebSocket(url),
    random: opts.random ?? (() => 0.5),
    setTimer: timers.setTimer,
    clearTimer: timers.clearTimer,
    now: timers.now,
  });
  return { socket, timers, frames, states, reasons, getToken, readies: () => readies };
}

describe('URL y frames', () => {
  it('converts http(s) to ws(s)', () => {
    expect(toWebSocketUrl('https://a.test/api/v1/chat/socket')).toBe(
      'wss://a.test/api/v1/chat/socket',
    );
    expect(toWebSocketUrl('http://localhost:8000/api/v1/chat/socket')).toBe(
      'ws://localhost:8000/api/v1/chat/socket',
    );
  });
  it('ignores non-JSON and unknown frames', () => {
    expect(parseServerFrame('nope')).toBeNull();
    expect(parseServerFrame('{"type":"mystery"}')).toBeNull();
    expect(parseServerFrame(42)).toBeNull();
    expect(parseServerFrame('{"type":"pong"}')).toEqual({ type: 'pong' });
  });
});

describe('ChatSocket', () => {
  it('sends the token only in the first frame (never in the URL) and becomes open on ready', async () => {
    const { socket, states, readies } = setup();
    socket.start();
    await flush();
    const ws = FakeWebSocket.last;
    expect(ws.url).not.toMatch(/tok-1|token/);
    ws.open();
    expect(ws.frames()).toEqual([{ type: 'auth', token: 'tok-1' }]);
    expect(states.at(-1)).toBe('connecting');
    ws.serverSend({ type: 'ready', heartbeatSeconds: 25, policyVersion: 'chat-1' });
    expect(socket.getState()).toBe('open');
    expect(readies()).toBe(1);
  });

  it('delivers server frames and answers a ping every 25 s', async () => {
    const { socket, timers, frames } = setup();
    socket.start();
    await flush();
    const ws = FakeWebSocket.last;
    ws.ready();
    ws.serverSend({ type: 'conversation.changed', conversationId: 'c1' });
    expect(frames).toEqual([{ type: 'conversation.changed', conversationId: 'c1' }]);
    timers.advance(PING_EVERY_MS);
    expect(ws.frames().filter((f) => f.type === 'ping')).toHaveLength(1);
    ws.serverSend({ type: 'pong' });
    timers.advance(PING_EVERY_MS);
    expect(ws.frames().filter((f) => f.type === 'ping')).toHaveLength(2);
  });

  it('reconnects with exponential backoff and jitter, capped at 30 s', () => {
    expect(backoffDelay(0, () => 0)).toBe(500);
    expect(backoffDelay(0, () => 1)).toBe(1000);
    expect(backoffDelay(3, () => 1)).toBe(8000);
    expect(backoffDelay(10, () => 1)).toBe(BACKOFF_MAX_MS);
    expect(backoffDelay(10, () => 0)).toBe(BACKOFF_MAX_MS / 2);
  });

  it('retries after a network drop, waits longer each time and resets on ready', async () => {
    const { socket, timers, readies } = setup({ random: () => 1 });
    socket.start();
    await flush();
    FakeWebSocket.last.serverClose(1006);
    expect(socket.getState()).toBe('backoff');
    expect(timers.delays()).toEqual([1000]);
    timers.advance(1000);
    await flush();
    expect(FakeWebSocket.instances).toHaveLength(2);
    FakeWebSocket.last.serverClose(1006);
    expect(timers.delays()).toEqual([2000]);
    timers.advance(2000);
    await flush();
    FakeWebSocket.last.ready();
    expect(readies()).toBe(1);
    FakeWebSocket.last.serverClose(1006);
    expect(timers.delays()).toEqual([1000]);
  });

  it('gives up after the attempt limit and resumes when the app returns to the foreground', async () => {
    const { socket, timers, states, reasons } = setup({ random: () => 1 });
    socket.start();
    await flush();
    for (let i = 0; i < MAX_ATTEMPTS; i += 1) {
      FakeWebSocket.last.serverClose(1006);
      timers.advance(BACKOFF_MAX_MS);
      await flush();
    }
    FakeWebSocket.last.serverClose(1006);
    expect(socket.getState()).toBe('halted');
    expect(reasons.at(-1)).toBe('gave_up');
    const before = FakeWebSocket.instances.length;
    socket.setForeground(false);
    socket.setForeground(true);
    await flush();
    expect(FakeWebSocket.instances.length).toBe(before + 1);
    expect(states).toContain('paused');
  });

  it('4401: renews the token once and reconnects; a second rejection stops', async () => {
    let n = 0;
    const { socket, getToken, reasons } = setup({
      token: () => Promise.resolve(`tok-${++n}`),
    });
    socket.start();
    await flush();
    FakeWebSocket.last.open();
    FakeWebSocket.last.serverClose(4401);
    await flush();
    expect(getToken).toHaveBeenLastCalledWith({ force: true });
    expect(FakeWebSocket.instances).toHaveLength(2);
    FakeWebSocket.last.open();
    expect(FakeWebSocket.last.frames()[0]).toEqual({ type: 'auth', token: 'tok-2' });
    FakeWebSocket.last.serverClose(4401);
    await flush();
    expect(socket.getState()).toBe('halted');
    expect(reasons.at(-1)).toBe('unauthenticated');
    expect(FakeWebSocket.instances).toHaveLength(2);
  });

  it('4401: stops when the token cannot be renewed', async () => {
    let calls = 0;
    const { socket, reasons } = setup({
      token: () => (++calls === 1 ? Promise.resolve('tok') : Promise.reject(new Error('expired'))),
    });
    socket.start();
    await flush();
    FakeWebSocket.last.serverClose(4401);
    await flush();
    expect(socket.getState()).toBe('halted');
    expect(reasons.at(-1)).toBe('unauthenticated');
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it('C-10: a network failure while getting the token is retried, not halted', async () => {
    let calls = 0;
    const { socket, timers } = setup({
      token: () =>
        ++calls === 1 ? Promise.reject(new AuthError({ kind: 'network' })) : Promise.resolve('tok'),
    });
    socket.start();
    await flush();
    expect(socket.getState()).toBe('backoff');
    timers.advance(60_000);
    await flush();
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it('stops without a session (no token)', async () => {
    const { socket } = setup({ token: () => Promise.resolve(null) });
    socket.start();
    await flush();
    expect(socket.getState()).toBe('halted');
    expect(FakeWebSocket.instances).toHaveLength(0);
  });

  it('4403: never reconnects (the safety status is refreshed by the app)', async () => {
    const { socket, timers, reasons } = setup();
    socket.start();
    await flush();
    FakeWebSocket.last.ready();
    FakeWebSocket.last.serverClose(4403);
    expect(socket.getState()).toBe('halted');
    expect(reasons.at(-1)).toBe('forbidden');
    expect(timers.count()).toBe(0);
    timers.advance(120_000);
    await flush();
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it('4409: does not reconnect until the app returns to the foreground', async () => {
    const { socket, timers, reasons } = setup();
    socket.start();
    await flush();
    FakeWebSocket.last.ready();
    FakeWebSocket.last.serverClose(4409);
    expect(reasons.at(-1)).toBe('replaced');
    timers.advance(120_000);
    await flush();
    expect(FakeWebSocket.instances).toHaveLength(1);
    socket.setForeground(false);
    socket.setForeground(true);
    await flush();
    expect(FakeWebSocket.instances).toHaveLength(2);
  });

  it.each([4408, 4400, 1009, 4429, 1001])('%s: backs off and retries', async (code) => {
    const { socket, timers } = setup();
    socket.start();
    await flush();
    FakeWebSocket.last.serverClose(code);
    expect(socket.getState()).toBe('backoff');
    timers.advance(BACKOFF_MAX_MS);
    await flush();
    expect(FakeWebSocket.instances).toHaveLength(2);
  });

  it('pauses in the background (closes) and reconnects in the foreground', async () => {
    const { socket } = setup();
    socket.start();
    await flush();
    const first = FakeWebSocket.last;
    first.ready();
    socket.setForeground(false);
    expect(first.closedWith).toBe(1000);
    expect(socket.getState()).toBe('paused');
    socket.setForeground(true);
    await flush();
    expect(FakeWebSocket.instances).toHaveLength(2);
  });

  it('stop() closes the socket and never reconnects, even from a late close or timers', async () => {
    const { socket, timers, states } = setup();
    socket.start();
    await flush();
    const ws = FakeWebSocket.last;
    ws.ready();
    socket.stop();
    expect(ws.closedWith).toBe(1000);
    ws.serverClose(1006);
    timers.advance(120_000);
    await flush();
    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(states.at(-1)).toBe('stopped');
  });

  it('reconnects when the server stops answering (idle limit)', async () => {
    const { socket, timers } = setup();
    socket.start();
    await flush();
    FakeWebSocket.last.ready();
    // Sin pong durante más de 75 s: el siguiente ping detecta el silencio y reconecta.
    timers.advance(PING_EVERY_MS * 4);
    await flush();
    timers.advance(BACKOFF_MAX_MS);
    await flush();
    expect(FakeWebSocket.instances.length).toBeGreaterThanOrEqual(2);
  });
});
