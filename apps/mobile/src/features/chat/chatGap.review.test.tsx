// Revisión independiente D (Fase 9): pruebas adversarias de la app. D-01 corregido (antes `it.failing`).
import { screen, waitFor } from '@testing-library/react-native';

import { applyRealtimeEvent, CHAT_MESSAGES_ROOT, chatMessagesKey } from './hooks';
import type { MessagesCache } from './hooks';
import { fakeConv, msg } from '@/test/fakeChat';
import type { ChatMessage } from '@/domain/chat';

import { ConversationScreen } from './ConversationScreen';
import { renderChat, setupChat } from './testKit';

jest.mock('expo-router', () => ({
  useRouter: () => ({
    replace: jest.fn(),
    push: jest.fn(),
    back: jest.fn(),
    canGoBack: () => true,
  }),
}));

const at = new Date().toISOString();
const wire = (seq: number, body: string): ChatMessage => ({
  id: `msg-${seq}`,
  conversationId: 'c1',
  seq,
  sentByMe: false,
  body,
  createdAt: at,
  clientMessageId: null,
});

function seeded() {
  const conv = fakeConv('c1', 'Lucía', {
    messages: [1, 2, 3, 4, 5].map((n) => msg(n, false, `mensaje ${n}`, at)),
    myRead: 2,
  });
  return { conv, ...setupChat([conv]) };
}

describe('D-01 · un mensaje en vivo no puede abrir un hueco permanente', () => {
  // Escenario: la caché tiene hasta el seq 2 (conversación cerrada). Mientras la persona estaba sin
  // conexión llegaron 3 y 4; al reconectar llega EN VIVO el 5 y se fusiona directamente. Al abrir
  // la conversación, la recuperación pide `after=<último seq conocido>` = 5 y 3-4 no vuelven nunca.
  it('shows the messages that arrived while offline once the conversation is opened', async () => {
    const { conv, ...kit } = seeded();
    const key = chatMessagesKey(conv.id);
    const cache: MessagesCache = {
      items: [wire(1, 'mensaje 1'), wire(2, 'mensaje 2')],
      hasMore: false,
    };
    kit.queryClient.setQueryData(key, cache);
    applyRealtimeEvent(kit.queryClient, {
      kind: 'frame',
      frame: { type: 'message.created', conversationId: conv.id, message: wire(5, 'mensaje 5') },
    });
    void kit.queryClient.invalidateQueries({ queryKey: CHAT_MESSAGES_ROOT });
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await waitFor(() => expect(screen.getByText('mensaje 5')).toBeTruthy());
    await waitFor(() => expect(screen.getByText('mensaje 3')).toBeTruthy(), { timeout: 1500 });
    expect(screen.getByText('mensaje 4')).toBeTruthy();
  });

  it('marks as read only what is on screen (recovers the gap first)', async () => {
    const { conv, ...kit } = seeded();
    const cache: MessagesCache = {
      items: [wire(1, 'mensaje 1'), wire(2, 'mensaje 2')],
      hasMore: false,
    };
    kit.queryClient.setQueryData(chatMessagesKey(conv.id), cache);
    applyRealtimeEvent(kit.queryClient, {
      kind: 'frame',
      frame: { type: 'message.created', conversationId: conv.id, message: wire(5, 'mensaje 5') },
    });
    void kit.queryClient.invalidateQueries({ queryKey: CHAT_MESSAGES_ROOT });
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    await waitFor(() => expect(screen.getByText('mensaje 5')).toBeTruthy());
    // Mientras 3 y 4 no están en pantalla no puede salir upToSeq=5; tras recuperarlos, sí.
    expect(
      screen.queryByText('mensaje 3') === null && kit.chat.readCalls.some((c) => c.upToSeq >= 5),
    ).toBe(false);
    await waitFor(() => expect(screen.getByText('mensaje 3')).toBeTruthy());
    expect(screen.getByText('mensaje 4')).toBeTruthy();
    await waitFor(() => expect(kit.chat.readCalls.some((c) => c.upToSeq === 5)).toBe(true));
    expect(kit.chat.readCalls.every((c) => c.upToSeq <= 5)).toBe(true);
  });
});

describe('Texto plano', () => {
  it('shows HTML, Markdown and links literally (no interpretation)', async () => {
    const body =
      '<img src=x onerror=alert(1)> **negrita** [a](https://evil.example) https://evil.example';
    const conv = fakeConv('c1', 'Lucía', { messages: [msg(1, false, body, at)] });
    const kit = setupChat([conv]);
    await renderChat(<ConversationScreen id={conv.id} />, kit);
    const node = await screen.findByTestId('message-text-msg-1');
    expect(node.props.children).toBe(body);
    expect(screen.queryByRole('link')).toBeNull();
  });
});
