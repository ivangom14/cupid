import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import { createMockRepositories } from '@/data/mock';
import { AuthError } from '@/domain/auth/types';
import { createFakeApi } from '@/test/fakeApi';
import { fakeConv, msg } from '@/test/fakeChat';
import { renderWithProviders } from '@/test/utils';

import { ConversationsScreen, previewText } from './ConversationsScreen';
import { renderChat, setupChat } from './testKit';
import { badgeText, dayLabel, listTime } from './time';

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

beforeEach(() => {
  mockPush.mockClear();
  mockReplace.mockClear();
});

describe('Mensajes · lista', () => {
  it('shows a natural empty state that leads to «Para ti»', async () => {
    const kit = setupChat([]);
    await renderChat(<ConversationsScreen />, kit);
    expect(await screen.findByText('Aún no tienes conversaciones')).toBeTruthy();
    expect(screen.getByText('Cuando conectes con alguien, podréis hablar aquí.')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Ir a Para ti' }));
    expect(mockPush).toHaveBeenCalledWith('/recommendations');
  });

  it('lists conversations by activity with preview, «Tú: » prefix, time and unread counters', async () => {
    const kit = setupChat([
      fakeConv('old', 'Marta', {
        messages: [msg(1, true, 'Nos vemos', ago(3 * 3_600_000))],
        lastActivityAt: ago(3 * 3_600_000),
      }),
      fakeConv('new', 'Lucía', {
        messages: [
          msg(1, false, 'Hola', ago(60_000)),
          msg(2, false, '¿Qué tal?', ago(30_000)),
          msg(3, false, '¿Quedamos?', ago(10_000)),
        ],
        lastActivityAt: ago(10_000),
      }),
    ]);
    await renderChat(<ConversationsScreen />, kit);
    const list = await screen.findByTestId('conversation-list');
    const rows = within(list).getAllByTestId(/^conversation-(old|new)$/);
    expect(rows.map((r) => r.props.testID)).toEqual(['conversation-new', 'conversation-old']);
    expect(within(rows[0]!).getByText('Lucía, 31')).toBeTruthy();
    expect(within(rows[0]!).getByText('¿Quedamos?')).toBeTruthy();
    expect(within(screen.getByTestId('conversation-unread-new')).getByText('3')).toBeTruthy();
    expect(screen.queryByTestId('conversation-unread-old')).toBeNull();
    expect(within(rows[1]!).getByText('Tú: Nos vemos')).toBeTruthy();
    expect(rows[0]!.props.accessibilityLabel).toContain('3 mensajes sin leer');
    await fireEvent.press(rows[0]!);
    expect(mockPush).toHaveBeenCalledWith('/chat/new');
  });

  it('caps big unread numbers at «9+» (list and tab badge)', async () => {
    const messages = Array.from({ length: 12 }, (_, i) => msg(i + 1, false, `m${i}`));
    const kit = setupChat([fakeConv('c1', 'Lucía', { messages })]);
    await renderChat(<ConversationsScreen />, kit);
    expect(await screen.findByText('9+')).toBeTruthy();
    expect(badgeText(1)).toBe('1');
    expect(badgeText(9)).toBe('9');
    expect(badgeText(10)).toBe('9+');
    expect(badgeText(250)).toBe('9+');
  });

  it('shows an error with a retry', async () => {
    const kit = setupChat([fakeConv('c1', 'Lucía')]);
    // La consulta reintenta una vez sola antes de mostrar el error.
    kit.api.failNext('GET /conversations', new AuthError({ kind: 'network' }));
    kit.api.failNext('GET /conversations', new AuthError({ kind: 'network' }));
    await renderChat(<ConversationsScreen />, kit);
    expect(await screen.findByText('No hemos podido cargar los datos')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByTestId('conversation-c1')).toBeTruthy();
  });

  it('warns when contact is restricted instead of listing conversations', async () => {
    const kit = setupChat([fakeConv('c1', 'Lucía')]);
    kit.safety.restricted = ['contact'];
    await renderChat(<ConversationsScreen />, kit);
    expect(await screen.findByTestId('chat-restricted')).toBeTruthy();
    expect(
      screen.getByText('Esta función no está disponible ahora mismo en tu cuenta.'),
    ).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Ver mis medidas' }));
    expect(mockPush).toHaveBeenCalledWith('/safety/measures');
  });

  it('refetches when the tab becomes active again', async () => {
    const kit = setupChat([fakeConv('c1', 'Lucía')]);
    const view = await renderChat(<ConversationsScreen active />, kit);
    await screen.findByTestId('conversation-c1');
    await view.rerenderUi(<ConversationsScreen active={false} />);
    kit.chat.convs.push(fakeConv('c2', 'Marta'));
    await view.rerenderUi(<ConversationsScreen active />);
    expect(await screen.findByTestId('conversation-c2')).toBeTruthy();
  });

  it('in the demo there are no conversations and no API call is made', async () => {
    const api = createFakeApi();
    await renderWithProviders(<ConversationsScreen />, {
      repositories: createMockRepositories({ latencyMs: 0 }),
    });
    expect(await screen.findByText('Los mensajes son de las cuentas')).toBeTruthy();
    expect(screen.getByText(/solo existen con una cuenta real/)).toBeTruthy();
    expect(screen.getByLabelText('Modo demostración: perfiles y datos ficticios')).toBeTruthy();
    expect(screen.queryByTestId('conversation-list')).toBeNull();
    await waitFor(() => expect(api.calls).toHaveLength(0));
  });
});

describe('formato de fechas', () => {
  const now = new Date(2026, 11, 20, 15, 30);
  it('formats the list time in Spanish', () => {
    expect(listTime(new Date(2026, 11, 20, 9, 5).toISOString(), now)).toBe('09:05');
    expect(listTime(new Date(2026, 11, 19, 23, 59).toISOString(), now)).toBe('Ayer');
    expect(listTime(new Date(2026, 11, 16, 12, 0).toISOString(), now)).toBe('miércoles');
    expect(listTime(new Date(2026, 10, 1, 12, 0).toISOString(), now)).toBe('01/11/2026');
    expect(listTime('nope', now)).toBe('');
  });
  it('labels days', () => {
    expect(dayLabel(new Date(2026, 11, 20, 1, 0).toISOString(), now)).toBe('Hoy');
    expect(dayLabel(new Date(2026, 11, 19, 1, 0).toISOString(), now)).toBe('Ayer');
    expect(dayLabel(new Date(2026, 11, 12, 1, 0).toISOString(), now)).toBe(
      'sábado 12 de diciembre',
    );
    expect(dayLabel(new Date(2025, 2, 3, 1, 0).toISOString(), now)).toBe(
      'lunes 3 de marzo de 2025',
    );
  });
  it('previews with «Tú: »', () => {
    const base = {
      id: 'x',
      profile: {} as never,
      unreadCount: 0,
      lastActivityAt: '',
    };
    expect(previewText({ ...base, lastMessage: null })).toMatch(/Aún no hay mensajes/);
    expect(
      previewText({
        ...base,
        lastMessage: { preview: 'Hola', sentByMe: true, createdAt: '', seq: 1 },
      }),
    ).toBe('Tú: Hola');
  });
});
