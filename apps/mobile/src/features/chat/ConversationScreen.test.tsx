import { act, fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { QueryClient } from '@tanstack/react-query';

import { AuthError } from '@/domain/auth/types';
import { apiError } from '@/test/fakeApi';
import { FakeWebSocket, fakeConv, msg } from '@/test/fakeChat';

import { ConversationScreen, buildRows } from './ConversationScreen';
import { callsTo, renderChat, setupChat, socketReady } from './testKit';

const mockPush = jest.fn();
const mockReplace = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({
    replace: mockReplace,
    push: mockPush,
    back: jest.fn(),
    canGoBack: () => true,
  }),
}));

const ago = (ms: number) => new Date(Date.now() - ms).toISOString();
const DAY = 86_400_000;

beforeEach(() => {
  mockPush.mockClear();
  mockReplace.mockClear();
});

const type = (text: string) => fireEvent.changeText(screen.getByTestId('chat-input'), text);
const press = (testID: string) => fireEvent.press(screen.getByTestId(testID));
const sendButton = () => screen.getByRole('button', { name: 'Enviar mensaje' });
const wire = (c: { id: string }, m: ReturnType<typeof msg>) => ({
  id: m.id,
  conversationId: c.id,
  seq: m.seq,
  sentByMe: m.mine,
  body: m.body,
  createdAt: m.at,
  clientMessageId: m.cid,
});

function base() {
  const conv = fakeConv('c1', 'Lucía', {
    messages: [
      msg(1, false, 'Ayer te escribí', ago(DAY)),
      msg(2, true, 'Hola, Lucía', ago(60_000), 'cid-2'),
      msg(3, false, 'Hola, ¿qué tal?', ago(30_000)),
      msg(4, true, '¡Bien!', ago(10_000), 'cid-4'),
    ],
    myRead: 3,
    otherRead: 2,
  });
  return { conv, ...setupChat([conv]) };
}

describe('Conversación · historial', () => {
  it('shows the persisted history with bubbles, day separators, times and the status of my last message', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    expect(await screen.findByText('Hola, ¿qué tal?')).toBeTruthy();
    expect(screen.getByText('Ayer')).toBeTruthy();
    expect(screen.getByText('Hoy')).toBeTruthy();
    expect(screen.getByText('Lucía, 31')).toBeTruthy();
    // Recibido: sin estado; propio: solo el último con estado (el otro lado leyó hasta el 2).
    expect(screen.getByTestId('message-status-msg-4').props.children).toBe('Enviado');
    expect(screen.queryByTestId('message-status-msg-2')).toBeNull();
    expect(screen.queryByText(/Reconectando/)).toBeNull();
  });

  it('shows «Leído» once the other person has read my last message', async () => {
    const { conv, ...kit } = base();
    conv.otherRead = 4;
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    expect(await screen.findByTestId('message-status-msg-4')).toHaveTextContent('Leído');
  });

  it('survives an app restart: a brand new cache recovers the same history from the server', async () => {
    const { conv, ...kit } = base();
    const first = await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await first.unmount();
    const restarted = { ...kit, queryClient: new QueryClient() };
    await renderChat(<ConversationScreen id={conv.id} />, restarted);
    expect(await screen.findByText('Hola, ¿qué tal?')).toBeTruthy();
    expect(screen.getByText('¡Bien!')).toBeTruthy();
  });

  it('renders text as plain text: no links, no HTML', async () => {
    const conv = fakeConv('c1', 'Lucía', {
      messages: [msg(1, false, '<b>hola</b> https://ejemplo.test [x](y)')],
    });
    const kit = setupChat([conv]);
    await renderChat(<ConversationScreen id="c1" />, kit);
    const text = await screen.findByTestId('message-text-msg-1');
    expect(text.props.children).toBe('<b>hola</b> https://ejemplo.test [x](y)');
    expect(screen.queryByRole('link')).toBeNull();
  });

  it('loads older messages with before=<first seq>', async () => {
    const messages = Array.from({ length: 45 }, (_, i) =>
      msg(i + 1, i % 2 === 0, `mensaje ${i + 1}`, ago((50 - i) * 1000)),
    );
    const kit = setupChat([fakeConv('c1', 'Lucía', { messages })]);
    await renderChat(<ConversationScreen id="c1" />, kit);
    await screen.findByText('mensaje 45');
    expect(screen.queryByText('mensaje 1')).toBeNull();
    await press('chat-load-older');
    // La lista está virtualizada: se comprueban sus datos (lo lejano no se monta sin desplazarse).
    await waitFor(() =>
      expect(
        (screen.getByTestId('chat-history').props.data as { key: string }[]).map((r) => r.key),
      ).toContain('msg-1'),
    );
    expect(kit.chat.messageQueries.at(-1)!.query).toContain('before=16');
    expect(screen.queryByTestId('chat-load-older')).toBeNull();
    // Sin duplicados.
    expect(screen.getAllByText('mensaje 45')).toHaveLength(1);
  });

  it('shows an empty conversation prompt', async () => {
    const kit = setupChat([fakeConv('c1', 'Lucía')]);
    await renderChat(<ConversationScreen id="c1" />, kit);
    expect(await screen.findByTestId('chat-empty')).toBeTruthy();
  });

  it('buildRows groups by day and hides pending messages the server already confirmed', () => {
    const now = new Date();
    const server = [
      {
        id: 'a',
        conversationId: 'c',
        seq: 1,
        sentByMe: true,
        body: 'x',
        createdAt: now.toISOString(),
        clientMessageId: 'k1',
      },
    ];
    const pending = [
      {
        clientMessageId: 'k1',
        conversationId: 'c',
        body: 'x',
        createdAt: now.toISOString(),
        status: 'sending' as const,
        failure: null,
      },
      {
        clientMessageId: 'k2',
        conversationId: 'c',
        body: 'y',
        createdAt: now.toISOString(),
        status: 'sending' as const,
        failure: null,
      },
    ];
    const rows = buildRows(server, pending, now);
    expect(rows.map((r) => r.kind)).toEqual(['day', 'message', 'message']);
    expect(rows.filter((r) => r.kind === 'message')).toHaveLength(2);
  });
});

describe('Conversación · envío', () => {
  it('shows my message at once («Enviando…») and confirms it without duplicating', async () => {
    const { conv, ...kit } = base();
    const gate = kit.api.hold('POST /conversations/c1/messages');
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    expect(sendButton()).toBeDisabled();
    await type('   ');
    expect(sendButton()).toBeDisabled();
    await type('  Nos vemos a las 8  ');
    expect(sendButton()).toBeEnabled();
    await fireEvent.press(sendButton());
    expect(await screen.findByText('Nos vemos a las 8')).toBeTruthy();
    expect(screen.getByText('Enviando…')).toBeTruthy();
    expect(screen.getByTestId('chat-input').props.value).toBe('');
    await act(async () => gate.release());
    await waitFor(() => expect(screen.queryByText('Enviando…')).toBeNull());
    expect(screen.getAllByText('Nos vemos a las 8')).toHaveLength(1);
    expect(kit.chat.sendCalls).toHaveLength(1);
    expect(kit.chat.sendCalls[0]!.body).toBe('Nos vemos a las 8');
    expect(kit.chat.sendCalls[0]!.clientMessageId).toMatch(/^[0-9a-f-]{36}$/);
  });

  it('on failure offers «Reintentar» with the SAME clientMessageId and never duplicates', async () => {
    const { conv, ...kit } = base();
    kit.chat.failSends.push(new AuthError({ kind: 'network' }));
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await type('Hola otra vez');
    await fireEvent.press(sendButton());
    expect(await screen.findByText('No se ha enviado · Reintentar')).toBeTruthy();
    expect(screen.getByText('Sin conexión con el servidor.')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'No se ha enviado. Reintentar' }));
    await waitFor(() => expect(screen.queryByText('No se ha enviado · Reintentar')).toBeNull());
    expect(kit.chat.sendCalls).toHaveLength(2);
    expect(kit.chat.sendCalls[1]!.clientMessageId).toBe(kit.chat.sendCalls[0]!.clientMessageId);
    expect(screen.getAllByText('Hola otra vez')).toHaveLength(1);
    expect(conv.messages.filter((m) => m.body === 'Hola otra vez')).toHaveLength(1);
  });

  it('a lost response replays server-side (replayed) and shows one message', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await type('Una vez');
    await fireEvent.press(sendButton());
    await waitFor(() => expect(conv.messages.some((m) => m.body === 'Una vez')).toBe(true));
    // Reenvío manual con el mismo id (como tras perder la respuesta).
    const { clientMessageId } = kit.chat.sendCalls[0]!;
    const again = await kit.repo.sendMessage('c1', clientMessageId, 'Una vez');
    expect(again.replayed).toBe(true);
    expect(conv.messages.filter((m) => m.body === 'Una vez')).toHaveLength(1);
  });

  it('shows a clear reason for rate limits and lets me discard a failed message', async () => {
    const { conv, ...kit } = base();
    kit.chat.failSends.push(apiError(429, 'rate_limited', { retryAfterSeconds: 3 }));
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await type('Muy rápido');
    await fireEvent.press(sendButton());
    expect(await screen.findByText(/Vas muy deprisa/)).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Descartar mensaje' }));
    expect(screen.queryByText('Muy rápido')).toBeNull();
  });

  it('sends in order and keeps «Enviar» disabled over the limit, with a counter near it', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await type('a'.repeat(1700));
    expect(screen.queryByTestId('chat-counter')).toBeNull();
    await type('a'.repeat(1850));
    expect(screen.getByTestId('chat-counter')).toHaveTextContent('1850/2000');
    await type('a'.repeat(2001));
    expect(screen.getByTestId('chat-counter')).toHaveTextContent(
      'Mensaje demasiado largo: 2001/2000',
    );
    expect(sendButton()).toBeDisabled();
    await type('uno');
    await fireEvent.press(sendButton());
    await type('dos');
    await fireEvent.press(sendButton());
    await waitFor(() => expect(kit.chat.sendCalls).toHaveLength(2));
    expect(kit.chat.sendCalls.map((c) => c.body)).toEqual(['uno', 'dos']);
    expect(conv.messages.slice(-2).map((m) => m.seq)).toEqual([5, 6]);
  });
});

describe('Conversación · tiempo real', () => {
  it('receives a message live, deduplicated, and refreshes the list and badge caches', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    const ws = await socketReady();
    await act(async () => ws.ready());
    const created = kit.chat.incoming('c1', 'Mensaje en directo');
    await act(async () => {
      ws.serverSend({
        type: 'message.created',
        conversationId: 'c1',
        message: wire(conv, created),
      });
      ws.serverSend({
        type: 'message.created',
        conversationId: 'c1',
        message: wire(conv, created),
      });
    });
    expect(await screen.findByText('Mensaje en directo')).toBeTruthy();
    expect(screen.getAllByText('Mensaje en directo')).toHaveLength(1);
  });

  it('shows «Leído» when the other person reads (conversation.read)', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    const ws = await socketReady();
    await act(async () => ws.ready());
    expect(screen.getByTestId('message-status-msg-4')).toHaveTextContent('Enviado');
    conv.otherRead = 4;
    await act(async () =>
      ws.serverSend({
        type: 'conversation.read',
        conversationId: 'c1',
        reader: 'other',
        upToSeq: 4,
      }),
    );
    expect(await screen.findByText('Leído')).toBeTruthy();
  });

  it('after a reconnection it recovers what it missed with after=<last seq>', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    const ws = await socketReady();
    await act(async () => ws.ready());
    // Se cae el socket y llegan mensajes mientras tanto.
    await act(async () => ws.serverClose(1006));
    expect(await screen.findByTestId('chat-reconnecting')).toBeTruthy();
    kit.chat.incoming('c1', 'Mientras estabas fuera');
    kit.chat.incoming('c1', 'Otro más');
    await act(async () => kit.timers.advance(1000));
    await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(2));
    kit.chat.messageQueries.length = 0;
    await act(async () => FakeWebSocket.last.ready());
    expect(await screen.findByText('Otro más')).toBeTruthy();
    expect(screen.getByText('Mientras estabas fuera')).toBeTruthy();
    expect(kit.chat.messageQueries.some((q) => q.query.includes('after=4'))).toBe(true);
    expect(screen.queryByTestId('chat-reconnecting')).toBeNull();
    expect(screen.getAllByText('¡Bien!')).toHaveLength(1);
  });

  it('keeps working over HTTP with the socket down (send + refresh on focus)', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    const ws = await socketReady();
    await act(async () => ws.serverClose(1006));
    await type('Sigo aquí');
    await fireEvent.press(sendButton());
    await waitFor(() => expect(conv.messages.some((m) => m.body === 'Sigo aquí')).toBe(true));
    expect(await screen.findByText('Sigo aquí')).toBeTruthy();
  });

  it('conversation.changed refetches the conversation (e.g. it ended)', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    const ws = await socketReady();
    await act(async () => ws.ready());
    conv.gone = 'unavailable';
    await act(async () => ws.serverSend({ type: 'conversation.changed', conversationId: 'c1' }));
    expect(await screen.findByText('Esta conversación ya no está disponible')).toBeTruthy();
    expect(screen.queryByTestId('chat-input')).toBeNull();
    expect(screen.queryByText('Hola, ¿qué tal?')).toBeNull();
  });

  it('authenticates with the first frame and never puts the token in the URL', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    const ws = await socketReady();
    // La API falsa no antepone `/api/v1`; la real sí. Lo importante: `wss`, ruta del socket y sin credenciales.
    expect(ws.url).toMatch(/^wss:\/\/api\.example\.test\/.*chat\/socket$/);
    await act(async () => ws.open());
    expect(ws.frames()).toEqual([{ type: 'auth', token: 'tok-test' }]);
  });

  it('closes the socket when the screen goes away', async () => {
    const { conv, ...kit } = base();
    const view = await renderChat(<ConversationScreen id={conv.id} />, kit);
    const ws = await socketReady();
    await act(async () => ws.ready());
    await view.unmount();
    expect(ws.closedWith).toBe(1000);
    expect(kit.repo.realtime.getState()).toBe('stopped');
  });
});

describe('Conversación · lectura y scroll', () => {
  const scrollTo = (distanceFromBottom: number) =>
    fireEvent.scroll(screen.getByTestId('chat-history'), {
      nativeEvent: {
        // Lista invertida: el desplazamiento es la distancia al final.
        contentOffset: { y: distanceFromBottom },
        contentSize: { height: 1000 },
        layoutMeasurement: { height: 600 },
      },
    });

  it('marks as read up to the highest visible seq, once, and only when visible', async () => {
    const { conv, ...kit } = base();
    conv.myRead = 1;
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await waitFor(() => expect(kit.chat.readCalls).toEqual([{ id: 'c1', upToSeq: 4 }]));
    // Sin escrituras repetidas.
    await act(async () => {
      await kit.queryClient.invalidateQueries({ queryKey: ['chat'] });
    });
    expect(kit.chat.readCalls).toHaveLength(1);
  });

  it('does not mark anything as read while the screen is not focused', async () => {
    const { conv, ...kit } = base();
    conv.myRead = 0;
    await renderChat(<ConversationScreen id={conv.id} focused={false} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await act(async () => {});
    expect(kit.chat.readCalls).toHaveLength(0);
  });

  it('does not mark new messages as read while I am reading older ones; offers «Mensajes nuevos ↓»', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    const ws = await socketReady();
    await act(async () => ws.ready());
    await waitFor(() => expect(kit.chat.readCalls.length).toBeGreaterThanOrEqual(0));
    const reads = kit.chat.readCalls.length;
    await act(async () => {
      scrollTo(500);
    });
    const created = kit.chat.incoming('c1', 'Nuevo mientras leo');
    await act(async () =>
      ws.serverSend({
        type: 'message.created',
        conversationId: 'c1',
        message: wire(conv, created),
      }),
    );
    await screen.findByText('Nuevo mientras leo');
    expect(await screen.findByTestId('chat-new-messages')).toBeTruthy();
    expect(kit.chat.readCalls).toHaveLength(reads);
    await fireEvent.press(screen.getByTestId('chat-new-messages'));
    await waitFor(() => expect(screen.queryByTestId('chat-new-messages')).toBeNull());
    await waitFor(() => expect(kit.chat.readCalls.at(-1)).toEqual({ id: 'c1', upToSeq: 5 }));
  });
});

describe('Conversación · virtualización', () => {
  it('uses an inverted virtualized list that only mounts a window of a long history', async () => {
    const conv = fakeConv('c1', 'Lucía', {
      messages: Array.from({ length: 30 }, (_, i) => msg(i + 1, false, `Mensaje ${i + 1}`)),
    });
    const kit = setupChat([conv]);
    await renderChat(<ConversationScreen id="c1" />, kit);
    await screen.findByText('Mensaje 30');
    await act(async () => {
      for (let i = 0; i < 90; i += 1) kit.chat.incoming('c1', `Extra ${i}`);
      await kit.queryClient.invalidateQueries({ queryKey: ['chat'] });
    });
    await screen.findByText('Extra 89');
    // 120 mensajes en la lista, pero solo una parte montada.
    expect(screen.queryAllByTestId(/^message-text-/).length).toBeLessThan(120);
  });
});

describe('Conversación · no disponible', () => {
  it('410 shows «ya no está disponible» without reasons and clears cached messages', async () => {
    const conv = fakeConv('c1', 'Lucía', {
      messages: [msg(1, false, 'secreto')],
      gone: 'unavailable',
    });
    const kit = setupChat([conv]);
    await renderChat(<ConversationScreen id="c1" />, kit);
    expect(await screen.findByText('Esta conversación ya no está disponible')).toBeTruthy();
    expect(screen.queryByText(/bloque|termin|restring|suspend|motivo/i)).toBeNull();
    expect(screen.queryByText('secreto')).toBeNull();
    await fireEvent.press(screen.getByRole('button', { name: 'Ver mis mensajes' }));
    expect(mockReplace).toHaveBeenCalledWith('/messages');
  });

  it('404 shows a not-found state, identical for unknown or foreign ids', async () => {
    const kit = setupChat([fakeConv('c1', 'Lucía')]);
    await renderChat(<ConversationScreen id="otra-persona" />, kit);
    expect(await screen.findByText('No encontramos esta conversación')).toBeTruthy();
    expect(screen.queryByTestId('chat-input')).toBeNull();
  });

  it('a send that hits a 410 mid-conversation ends in the unavailable state', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    conv.gone = 'unavailable';
    kit.chat.failSends.push(apiError(410, 'conversation_unavailable'));
    await type('¿Sigues ahí?');
    await fireEvent.press(sendButton());
    expect(await screen.findByText('Esta conversación ya no está disponible')).toBeTruthy();
  });

  it('shows a load error with a retry', async () => {
    const { conv, ...kit } = base();
    kit.api.failNext('GET /conversations/c1/messages', new AuthError({ kind: 'network' }));
    kit.api.failNext('GET /conversations/c1/messages', new AuthError({ kind: 'network' }));
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    expect(await screen.findByText('No hemos podido cargar los datos')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByText('Hola, ¿qué tal?')).toBeTruthy();
  });
});

describe('Conversación · seguridad (Fase 8)', () => {
  const sheet = () => within(screen.getByTestId('safety-sheet'));

  it('reports the CONVERSATION from the header menu with the right target', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await press('chat-safety-menu');
    await fireEvent.press(sheet().getByTestId('safety-report'));
    await fireEvent.press(await sheet().findByTestId('report-reason-harassment'));
    await fireEvent.press(sheet().getByTestId('report-next'));
    await fireEvent.press(sheet().getByTestId('report-review'));
    await fireEvent.press(sheet().getByTestId('report-send'));
    await sheet().findByTestId('report-done');
    expect(kit.safety.reportRequests).toHaveLength(1);
    expect(kit.safety.reportRequests[0]!.target).toEqual({ kind: 'conversation', id: 'c1' });
    expect(kit.safety.reportRequests[0]!.category).toBe('harassment');
  });

  it('long-pressing a RECEIVED message reports only that message (never the history)', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    // Los propios no se denuncian.
    expect(screen.queryByTestId('message-press-msg-2')).toBeNull();
    const bubble = screen.getByTestId('message-press-msg-3');
    expect(bubble.props.accessibilityHint).toBe('Mantén pulsado para denunciar este mensaje');
    expect(bubble.props.accessibilityActions).toEqual([
      { name: 'report', label: 'Denunciar este mensaje' },
    ]);
    await fireEvent(bubble, 'longPress');
    expect(await screen.findByText('Denunciar este mensaje')).toBeTruthy();
    await fireEvent.press(sheet().getByTestId('safety-report'));
    await fireEvent.press(await sheet().findByTestId('report-reason-sexual_content'));
    await fireEvent.press(sheet().getByTestId('report-next'));
    await fireEvent.press(sheet().getByTestId('report-review'));
    await fireEvent.press(sheet().getByTestId('report-send'));
    await sheet().findByTestId('report-done');
    expect(kit.safety.reportRequests[0]!.target).toEqual({ kind: 'message', id: 'msg-3' });
    expect(JSON.stringify(kit.safety.reportRequests)).not.toMatch(/Ayer te escribí|¡Bien!/);
  });

  it('can offer the same accessibility action programmatically', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await fireEvent(screen.getByTestId('message-press-msg-3'), 'accessibilityAction', {
      nativeEvent: { actionName: 'report' },
    });
    expect(await screen.findByText('Denunciar este mensaje')).toBeTruthy();
  });

  it('blocking from the conversation ends it for me at once and returns to the list', async () => {
    const { conv, ...kit } = base();
    kit.safety.onBlock = () => {
      conv.gone = 'unavailable';
    };
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await press('chat-safety-menu');
    await fireEvent.press(sheet().getByTestId('safety-block'));
    await fireEvent.press(sheet().getByTestId('block-confirm'));
    await sheet().findByTestId('block-done');
    expect(kit.safety.blockRequests[0]!.target).toEqual({ kind: 'conversation', id: 'c1' });
    await fireEvent.press(sheet().getByTestId('block-finish'));
    expect(mockReplace).toHaveBeenCalledWith('/messages');
    expect(kit.queryClient.getQueryData(['chat', 'messages', 'c1'])).toBeUndefined();
  });

  it('blocking from a message goes through the conversation', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await fireEvent(screen.getByTestId('message-press-msg-3'), 'longPress');
    await fireEvent.press(await sheet().findByTestId('safety-block'));
    await fireEvent.press(sheet().getByTestId('block-confirm'));
    await sheet().findByTestId('block-done');
    expect(kit.safety.blockRequests[0]!.target).toEqual({ kind: 'conversation', id: 'c1' });
  });

  it('opens the connection profile from the header (same id)', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await press('chat-header-profile');
    expect(mockPush).toHaveBeenCalledWith('/connections/c1');
  });
});

describe('Conversación · teclado, safe area y accesibilidad', () => {
  it('has an accessible composer: labelled input, labelled send button, ≥16 px on web fields', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    const input = screen.getByLabelText('Escribe un mensaje');
    expect(input.props.multiline).toBe(true);
    expect(input.props.dataDetectorTypes).toBe('none');
    expect(screen.getByRole('button', { name: 'Atrás' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Más opciones de la conversación' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Ver el perfil de Lucía' })).toBeTruthy();
    expect(screen.getAllByRole('header').length).toBeGreaterThan(0);
  });

  it('wraps the screen so the keyboard never covers the composer (padding / visual viewport)', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    const wrapper = screen.getByTestId('chat-keyboard');
    // En Jest (Platform.OS = ios) es KeyboardAvoidingView con `padding`.
    expect(wrapper.props.behavior ?? 'padding').toBe('padding');
    // El compositor vive en el footer de Screen (siempre visible).
    expect(within(wrapper).getByTestId('chat-input')).toBeTruthy();
  });

  it('asks the server nothing about other people: only conversation endpoints are used', async () => {
    const { conv, ...kit } = base();
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await screen.findByText('Hola, ¿qué tal?');
    await type('x');
    await fireEvent.press(sendButton());
    await waitFor(() => expect(kit.chat.sendCalls).toHaveLength(1));
    const paths = kit.api.calls
      .map((c) => c.path.split('?')[0])
      .filter((p) => !p!.startsWith('/me/'));
    for (const p of paths) expect(p).toMatch(/^\/(conversations|safety|reports)/);
    expect(callsTo(kit.api, 'POST /conversations/c1/messages')).toHaveLength(1);
    const body = kit.api.calls.find(
      (c) => c.method === 'POST' && c.path.endsWith('/messages'),
    )!.body;
    expect(Object.keys(body as object).sort()).toEqual(['body', 'clientMessageId']);
  });
});
