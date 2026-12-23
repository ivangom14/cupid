import { FakeWebSocket, manualTimers } from '@/test/fakeChat';

import { createChatRealtime } from './chatRealtime';

const flush = () => new Promise<void>((resolve) => setTimeout(resolve, 0));

describe('createChatRealtime', () => {
  it('dispose no avisa a los suscriptores (se llama durante el render del proveedor)', async () => {
    FakeWebSocket.reset();
    const timers = manualTimers();
    const realtime = createChatRealtime({
      httpUrl: 'https://api.example.test',
      getToken: () => Promise.resolve('tok-1'),
      socketOptions: {
        createSocket: (url: string) => new FakeWebSocket(url),
        setTimer: timers.setTimer,
        clearTimer: timers.clearTimer,
        now: timers.now,
      },
    });
    const seen: string[] = [];
    realtime.subscribe((event) => seen.push(event.kind));
    realtime.acquire();
    await flush();
    expect(realtime.getState()).not.toBe('stopped');
    seen.length = 0;
    realtime.dispose();
    expect(seen).toEqual([]);
    expect(realtime.getState()).toBe('stopped');
    // Tras dispose no vuelve a arrancar.
    realtime.acquire();
    expect(realtime.getState()).toBe('stopped');
  });
});
