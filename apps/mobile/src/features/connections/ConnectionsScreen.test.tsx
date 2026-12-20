import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import { createApiRepositories } from '@/data/api';
import { createMockRepositories } from '@/data/mock';
import { ProfileScreen } from '@/features/profile/ProfileScreen';
import { AuthError } from '@/domain/auth/types';
import { createFakeApi } from '@/test/fakeApi';
import { installFakeConnections, type FakeConnections } from '@/test/fakeConnections';
import { renderWithProviders } from '@/test/utils';

import { setDecisionRetryDelaysForTests } from './decisionQueue';
import { ConnectionDetailScreen } from './ConnectionDetailScreen';
import { ConnectionsScreen, connectedSince } from './ConnectionsScreen';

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

const ACCOUNT = { kind: 'account', accountId: 'acc-a' } as const;
const signedIn = { status: 'signedIn', scope: ACCOUNT } as const;

function setup(matches: FakeConnections['matches'] = []) {
  const api = createFakeApi();
  const server = installFakeConnections(api, { matches });
  return { api, server, repositories: createApiRepositories(api.transport) };
}
const active = (id: string, name: string) =>
  ({ id, name, status: 'active', celebrate: false }) as const;

beforeEach(() => {
  setDecisionRetryDelaysForTests([]);
  mockPush.mockClear();
  mockReplace.mockClear();
});

describe('Mis conexiones', () => {
  it('lists active connections with name, age, city and connection date only', async () => {
    const { repositories } = setup([active('m1', 'Lucía'), active('m2', 'Marta')]);
    await renderWithProviders(<ConnectionsScreen />, { auth: signedIn, repositories });
    const row = await screen.findByTestId('connection-m1');
    expect(within(row).getByText('Lucía, 31')).toBeTruthy();
    expect(within(row).getByText('Madrid')).toBeTruthy();
    expect(within(row).getByText(/Conectados el 1\d? de/)).toBeTruthy();
    expect(screen.getByTestId('connection-m2')).toBeTruthy();
    // Sin mensajes, última conexión ni estado en línea.
    expect(screen.queryByText(/mensaje|en línea|última vez|activo/i)).toBeNull();
    await fireEvent.press(row);
    expect(mockPush).toHaveBeenCalledWith('/connections/m1');
  });

  it('formats the date in Spanish without time zones', () => {
    expect(connectedSince('2026-12-10T10:00:00.000Z')).toBe('10 de diciembre de 2026');
    expect(connectedSince('nope')).toBe('');
  });

  it('shows a natural empty state that leads to «Para ti»', async () => {
    const { repositories } = setup();
    await renderWithProviders(<ConnectionsScreen />, { auth: signedIn, repositories });
    expect(await screen.findByText('Aún no tienes conexiones')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Ir a Para ti' }));
    expect(mockPush).toHaveBeenCalledWith('/recommendations');
  });

  it('shows an error with a retry', async () => {
    const { api, repositories } = setup([active('m1', 'Lucía')]);
    api.failNext('GET /matches', new AuthError({ kind: 'network' }));
    await renderWithProviders(<ConnectionsScreen />, { auth: signedIn, repositories });
    expect(await screen.findByText('No hemos podido cargar los datos')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByTestId('connection-m1')).toBeTruthy();
  });

  it('does not exist in the demo (no API calls)', async () => {
    const api = createFakeApi();
    await renderWithProviders(<ConnectionsScreen />, {
      repositories: createMockRepositories({ latencyMs: 0 }),
    });
    expect(await screen.findByText('Las conexiones son de las cuentas')).toBeTruthy();
    expect(api.calls).toHaveLength(0);
  });
});

describe('Detalle de la conexión', () => {
  it('shows the authorised profile and common sparks, and no message button while the server says chat is unavailable', async () => {
    const { repositories } = setup([active('m1', 'Lucía')]);
    await renderWithProviders(<ConnectionDetailScreen id="m1" />, {
      auth: signedIn,
      repositories,
    });
    const detail = await screen.findByTestId('connection-detail');
    expect(within(detail).getByText('Lucía, 31')).toBeTruthy();
    expect(within(detail).getByText('Chispas en común')).toBeTruthy();
    expect(within(detail).getAllByText('Senderismo').length).toBeGreaterThan(0);
    expect(screen.queryByText(/llegará pronto/)).toBeNull();
    expect(screen.queryByRole('button', { name: /mensaje|chat|escribir/i })).toBeNull();
    expect(screen.queryByText(/km|%/)).toBeNull();
  });

  it('offers «Enviar mensaje» only when the server says chat is available, and opens /chat/[id]', async () => {
    const { repositories } = setup([{ ...active('m1', 'Lucía'), chat: true }]);
    await renderWithProviders(<ConnectionDetailScreen id="m1" />, {
      auth: signedIn,
      repositories,
    });
    await screen.findByTestId('connection-detail');
    await fireEvent.press(screen.getByTestId('send-message'));
    expect(mockPush).toHaveBeenCalledWith('/chat/m1');
  });

  it('ends the connection only after confirming, and leaves for the list', async () => {
    const { api, server, repositories } = setup([active('m1', 'Lucía')]);
    await renderWithProviders(<ConnectionDetailScreen id="m1" />, {
      auth: signedIn,
      repositories,
    });
    await screen.findByTestId('connection-detail');
    await fireEvent.press(screen.getByTestId('end-connection'));
    expect(screen.getByText('¿Finalizar la conexión con Lucía?')).toBeTruthy();
    expect(screen.getByText(/No le diremos quién la ha finalizado/)).toBeTruthy();
    expect(api.calls.some((c) => c.path === '/matches/m1/end')).toBe(false);
    await fireEvent.press(screen.getByRole('button', { name: 'Cancelar' }));
    expect(screen.getByTestId('end-connection')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('end-connection'));
    await fireEvent.press(screen.getByTestId('end-confirm-button'));
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/connections'));
    expect(server.matches[0]!.status).toBe('ended');
    const ends = api.calls.filter((c) => c.path === '/matches/m1/end');
    expect(ends).toHaveLength(1);
    expect((ends[0]!.body as { operationId: string }).operationId).toBeTruthy();
  });

  it('keeps the connection and says so when ending fails', async () => {
    const { api, repositories } = setup([active('m1', 'Lucía')]);
    await renderWithProviders(<ConnectionDetailScreen id="m1" />, {
      auth: signedIn,
      repositories,
    });
    await screen.findByTestId('connection-detail');
    api.failNext('POST /matches/m1/end', new AuthError({ kind: 'network' }));
    await fireEvent.press(screen.getByTestId('end-connection'));
    await fireEvent.press(screen.getByTestId('end-confirm-button'));
    expect(await screen.findByTestId('end-failure')).toBeTruthy();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it('an ended or unavailable connection is just gone', async () => {
    const { repositories, server } = setup([active('m1', 'Lucía')]);
    server.matches[0]!.status = 'ended';
    await renderWithProviders(<ConnectionDetailScreen id="m1" />, {
      auth: signedIn,
      repositories,
    });
    expect(await screen.findByText('Esta conexión ya no está disponible')).toBeTruthy();
    expect(screen.queryByTestId('end-connection')).toBeNull();
  });

  it('an unknown connection is the same «no disponible»', async () => {
    const { repositories } = setup();
    await renderWithProviders(<ConnectionDetailScreen id="zz" />, {
      auth: signedIn,
      repositories,
    });
    expect(await screen.findByText('Esta conexión ya no está disponible')).toBeTruthy();
  });
});

describe('Perfil: Mi impacto y Mis conexiones', () => {
  it('shows «Has contribuido a N conexiones» with aggregates only', async () => {
    const { server, repositories } = setup([active('m1', 'Lucía')]);
    server.impact = { connections: 3, supportedPairs: 4, recommendations: 6 };
    await renderWithProviders(<ProfileScreen />, { auth: signedIn, repositories });
    const impact = await screen.findByTestId('cupid-impact');
    expect(within(impact).getByText('Has contribuido a 3 conexiones')).toBeTruthy();
    expect(within(impact).getByLabelText('Parejas respaldadas: 4')).toBeTruthy();
    expect(within(impact).getByLabelText('Recomendaciones: 6')).toBeTruthy();
    expect(within(impact).queryByText(/%|ranking|puesto|nivel|enamorad/i)).toBeNull();
  });

  it('uses the singular', async () => {
    const { server, repositories } = setup();
    server.impact = { connections: 1, supportedPairs: 1, recommendations: 1 };
    await renderWithProviders(<ProfileScreen />, { auth: signedIn, repositories });
    expect(await screen.findByText('Has contribuido a 1 conexión')).toBeTruthy();
  });

  it('says a gentle zero when there are no connections yet', async () => {
    const { repositories } = setup();
    await renderWithProviders(<ProfileScreen />, { auth: signedIn, repositories });
    expect(await screen.findByText('Aún no has contribuido a ninguna conexión')).toBeTruthy();
  });

  it('shows an impact error without hiding the activity', async () => {
    const { api, repositories } = setup();
    api.failNext('GET /cupid/impact', new AuthError({ kind: 'network' }));
    await renderWithProviders(<ProfileScreen />, { auth: signedIn, repositories });
    expect(await screen.findByTestId('impact-error')).toBeTruthy();
    expect(await screen.findByTestId('cupid-activity')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Volver a cargar' }));
    expect(await screen.findByTestId('cupid-impact')).toBeTruthy();
  });

  it('«Mis conexiones» in the profile shows the real count and opens the list', async () => {
    const { repositories } = setup([active('m1', 'Lucía'), active('m2', 'Marta')]);
    await renderWithProviders(<ProfileScreen />, { auth: signedIn, repositories });
    const section = await screen.findByTestId('connections-section');
    expect(await within(section).findByLabelText('Conexiones activas: 2')).toBeTruthy();
    expect(within(section).queryByText('Demo')).toBeNull();
    await fireEvent.press(within(section).getByTestId('open-connections'));
    expect(mockPush).toHaveBeenCalledWith('/connections');
  });

  it('the demo profile keeps its local sections and never calls the API', async () => {
    const api = createFakeApi();
    await renderWithProviders(<ProfileScreen />, {
      repositories: createMockRepositories({ latencyMs: 0 }),
      roles: ['cupid', 'candidate'],
    });
    const section = await screen.findByTestId('connections-section');
    expect(within(section).getByText('Demo')).toBeTruthy();
    expect(screen.queryByTestId('cupid-impact')).toBeNull();
    expect(screen.queryByTestId('open-connections')).toBeNull();
    expect(api.calls).toHaveLength(0);
  });
});
