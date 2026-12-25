import AsyncStorage from '@react-native-async-storage/async-storage';
import { act, fireEvent, screen, waitFor } from '@testing-library/react-native';
import * as Notifications from 'expo-notifications';

import { InTabsContext, ScreenHeader } from '@/components';
import { createApiRepositories } from '@/data/api';
import { createMockRepositories } from '@/data/mock';
import { PushBridge } from '@/push';
import { resetRegistrationMemory } from '@/push/registration';
import { ProfileScreen } from '@/features/profile/ProfileScreen';
import { createFakeApi, emptyProfile, type FakeApi } from '@/test/fakeApi';
import { ACCOUNT_A } from '@/test/fakeHttp';
import { renderWithProviders } from '@/test/utils';
import { AuthError } from '@/domain/auth/types';

import { NotificationsScreen } from './NotificationsScreen';
import { PushPrompt } from './PushPrompt';
import { CONFLICT_MESSAGE, SettingsScreen } from './SettingsScreen';
import {
  installFakeNotifications,
  NID,
  notification,
  preferences,
  type FakeNotifications,
} from './testKit';

const mockPush = jest.fn();
let mockPath = '/profile';
jest.mock('expo-router', () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn(), canGoBack: () => true }),
  usePathname: () => mockPath,
}));

let mockProjectId: string | undefined = 'proj-1';
jest.mock('expo-constants', () => ({
  __esModule: true,
  default: {
    get expoConfig() {
      return { version: '0.1.0', extra: { eas: { projectId: mockProjectId } } };
    },
    executionEnvironment: 'bare',
    appOwnership: null,
  },
}));

const native = jest.mocked(Notifications);
const SIGNED_IN = {
  status: 'signedIn',
  scope: { kind: 'account', accountId: ACCOUNT_A.id },
  account: ACCOUNT_A,
} as const;

interface Kit {
  api: FakeApi;
  state: FakeNotifications;
}

function setup(init: Partial<FakeNotifications> = {}, roles = { cupid: true, seeking: true }): Kit {
  const api = createFakeApi({ profile: emptyProfile({ roles }) });
  const state = installFakeNotifications(api, init);
  return { api, state };
}

const render = (ui: React.ReactElement, { api }: Kit) =>
  renderWithProviders(ui, {
    auth: SIGNED_IN,
    repositories: createApiRepositories(api.transport),
  });

const requests = (api: FakeApi, prefix: string) =>
  api.calls.filter((c) => `${c.method} ${c.path}`.startsWith(prefix));

beforeEach(async () => {
  jest.clearAllMocks();
  resetRegistrationMemory();
  mockProjectId = 'proj-1';
  mockPath = '/profile';
  native.getPermissionsAsync.mockResolvedValue({
    status: 'undetermined',
    granted: false,
    canAskAgain: true,
  } as never);
  native.getLastNotificationResponseAsync.mockResolvedValue(null);
  await AsyncStorage.clear();
});

describe('centro de notificaciones', () => {
  it('vacío: explica qué aparecerá', async () => {
    await render(<NotificationsScreen />, setup());
    expect(await screen.findByText(/Aquí verás lo importante/)).toBeTruthy();
    expect(screen.getByTestId('notifications-read-all')).toBeDisabled();
  });

  it('pagina con cursor y marca el estado de cada aviso', async () => {
    const kit = setup({
      items: [
        notification(1),
        notification(2, { readAt: '2026-12-10T10:00:00Z', title: '3 recomendaciones nuevas' }),
        notification(3, { expired: true }),
        notification(4, { targetAvailable: false }),
      ],
    });
    await render(<NotificationsScreen />, kit);
    expect(await screen.findByText('Aviso 1')).toBeTruthy();
    expect(screen.getByTestId(`notification-unread-${NID(1)}`)).toBeTruthy();
    expect(screen.queryByTestId(`notification-unread-${NID(2)}`)).toBeNull();
    expect(screen.getByText('3 recomendaciones nuevas')).toBeTruthy();
    expect(screen.getByTestId(`notification-note-${NID(3)}`)).toHaveTextContent('· Caducada');
    expect(screen.queryByText('Aviso 4')).toBeNull();
    await fireEvent.press(screen.getByTestId('notifications-more'));
    expect(await screen.findByText('Aviso 4')).toBeTruthy();
    expect(screen.getByTestId(`notification-note-${NID(4)}`)).toHaveTextContent(
      '· Ya no está disponible',
    );
    expect(requests(kit.api, 'GET /me/notifications?cursor=3')).toHaveLength(1);
  });

  it('al tocar marca leída y navega al destino validado', async () => {
    const kit = setup({ items: [notification(1)] });
    await render(<NotificationsScreen />, kit);
    await fireEvent.press(await screen.findByTestId(`notification-${NID(1)}`));
    await waitFor(() => expect(requests(kit.api, 'PUT /me/notifications/')).toHaveLength(1));
    expect(mockPush).toHaveBeenCalledWith(`/connections/${NID(901)}`);
    expect(screen.queryByTestId(`notification-unread-${NID(1)}`)).toBeNull();
  });

  it('caducada, no disponible o con ref inválida: no navega', async () => {
    const kit = setup({
      items: [
        notification(1, { expired: true }),
        notification(2, { targetAvailable: false }),
        notification(3, { target: { kind: 'connection', ref: '../account/delete' } }),
      ],
    });
    await render(<NotificationsScreen />, kit);
    for (const n of [1, 2, 3]) {
      await fireEvent.press(await screen.findByTestId(`notification-${NID(n)}`));
    }
    expect(mockPush).not.toHaveBeenCalled();
  });

  it('si marcar falla revierte y avisa', async () => {
    const kit = setup({ items: [notification(1, { target: { kind: 'none' } })] });
    await render(<NotificationsScreen />, kit);
    const row = await screen.findByTestId(`notification-${NID(1)}`);
    kit.api.failNext('PUT /me/notifications/', new AuthError({ kind: 'network' }));
    await fireEvent.press(row);
    expect(await screen.findByTestId('notifications-mark-error')).toBeTruthy();
    expect(screen.getByTestId(`notification-unread-${NID(1)}`)).toBeTruthy();
  });

  it('marcar todas usa la creación más reciente de lo ya visto (no su actualización)', async () => {
    const kit = setup({
      items: [
        // Agrupada antigua actualizada después: su `updatedAt` no debe arrastrar a otras.
        notification(1, {
          createdAt: '2026-12-10T09:00:00.000Z',
          updatedAt: '2026-12-10T11:00:00.000Z',
        }),
        notification(2),
      ],
    });
    await render(<NotificationsScreen />, kit);
    await screen.findByText('Aviso 1');
    await fireEvent.press(screen.getByTestId('notifications-read-all'));
    await waitFor(() => expect(screen.queryByTestId(`notification-unread-${NID(1)}`)).toBeNull());
    expect(requests(kit.api, 'PUT /me/notifications/read-all')[0]!.body).toEqual({
      upTo: '2026-12-10T10:00:00.000Z',
    });
  });

  it('error de carga con reintento y aviso sin conexión con datos en caché', async () => {
    const kit = setup({ items: [notification(1)] });
    const offline = () => new AuthError({ kind: 'network' });
    kit.api.failNext('GET /me/notifications', offline());
    kit.api.failNext('GET /me/notifications', offline());
    kit.api.failNext('GET /me/notifications', offline());
    await render(<NotificationsScreen />, kit);
    expect(await screen.findByText(/no tienes conexión/, {}, { timeout: 4000 })).toBeTruthy();
    await fireEvent.press(screen.getByText('Reintentar'));
    expect(await screen.findByText('Aviso 1', {}, { timeout: 4000 })).toBeTruthy();
    for (let i = 0; i < 3; i += 1) kit.api.failNext('GET /me/notifications', offline());
    await fireEvent.press(screen.getByTestId('notifications-refresh'));
    expect(
      await screen.findByTestId('notifications-stale', {}, { timeout: 4000 }),
    ).toHaveTextContent(/Sin conexión/);
    expect(screen.getByText('Aviso 1')).toBeTruthy();
  });

  it('las acciones principales están en el pie, fuera de la lista', async () => {
    await render(<NotificationsScreen />, setup({ items: [notification(1)] }));
    const list = await screen.findByTestId('notification-list');
    expect(screen.getByTestId('notifications-settings')).toBeTruthy();
    expect(screen.getByTestId('notifications-read-all')).toBeTruthy();
    expect(JSON.stringify(list.props.data)).not.toContain('Preferencias');
    await fireEvent.press(screen.getByTestId('notifications-settings'));
    expect(mockPush).toHaveBeenCalledWith('/notifications/settings');
  });
});

describe('campana', () => {
  const header = (
    <InTabsContext.Provider value>
      <ScreenHeader title="Perfil" />
    </InTabsContext.Provider>
  );

  it('muestra las no leídas y abre el centro', async () => {
    await render(header, setup({ items: [notification(1), notification(2)] }));
    const bell = await screen.findByLabelText('Notificaciones, 2 sin leer');
    await fireEvent.press(bell);
    expect(mockPush).toHaveBeenCalledWith('/notifications');
  });

  it('99+ cuando hay tope', async () => {
    await render(header, setup({ items: [notification(1)], unreadCapped: true }));
    expect(await screen.findByLabelText('Notificaciones, más de 99 sin leer')).toBeTruthy();
    expect(screen.getByTestId('notification-bell-badge')).toHaveTextContent('99+');
  });

  it('en la demo no existe ni llama a la API', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    expect(repositories.notifications).toBeUndefined();
    await renderWithProviders(header, { repositories });
    expect(screen.queryByTestId('notification-bell')).toBeNull();
  });

  it('fuera de las pestañas no aparece', async () => {
    const kit = setup();
    await render(<ScreenHeader title="Editar" />, kit);
    expect(screen.queryByTestId('notification-bell')).toBeNull();
  });

  it('el Perfil de una cuenta enlaza con las preferencias', async () => {
    await render(<ProfileScreen />, setup());
    await fireEvent.press(await screen.findByTestId('open-notification-settings'));
    expect(mockPush).toHaveBeenCalledWith('/notifications/settings');
  });
});

describe('preferencias', () => {
  it('cambia el modo, una categoría y guarda con la versión', async () => {
    const kit = setup();
    await render(<SettingsScreen />, kit);
    await fireEvent.press(await screen.findByTestId('pref-mode-detailed'));
    await waitFor(() => expect(screen.getByTestId('pref-mode-detailed')).toBeChecked());
    await fireEvent.press(screen.getByTestId('pref-push-matches'));
    await waitFor(() => expect(screen.getByTestId('pref-push-matches')).not.toBeChecked());
    const bodies = requests(kit.api, 'PUT /me/notification-preferences').map((c) => c.body);
    expect(bodies).toEqual([
      { pushMode: 'detailed', expectedVersion: 1 },
      { categories: [{ category: 'matches', push: false }], expectedVersion: 2 },
    ]);
  });

  it('lo obligatorio no se puede editar y «sin push» desactiva los interruptores', async () => {
    const kit = setup({ prefs: preferences({ pushMode: 'off' }) });
    await render(<SettingsScreen />, kit);
    await screen.findByTestId('pref-push-account');
    expect(screen.queryByTestId('pref-inapp-account')).toBeNull();
    expect(screen.queryByTestId('pref-inapp-messages')).toBeNull();
    expect(screen.getByTestId('pref-inapp-matches')).toBeTruthy();
    expect(screen.getByTestId('pref-account-note')).toBeTruthy();
    expect(screen.getByTestId('pref-push-matches')).toBeDisabled();
  });

  it('409: recarga y avisa', async () => {
    const kit = setup();
    await render(<SettingsScreen />, kit);
    await screen.findByTestId('pref-mode-off');
    kit.state.prefs = preferences({ version: 7, pushMode: 'detailed' });
    await fireEvent.press(screen.getByTestId('pref-mode-off'));
    expect(await screen.findByText(CONFLICT_MESSAGE)).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId('pref-mode-detailed')).toBeChecked());
  });

  it('horario de silencio con la zona del dispositivo', async () => {
    const kit = setup();
    await render(<SettingsScreen />, kit);
    await fireEvent.press(await screen.findByTestId('pref-quiet'));
    await fireEvent.press(await screen.findByTestId('pref-quiet-start'));
    await fireEvent.press(screen.getByTestId('pref-quiet-start-option-22:30'));
    await waitFor(() => expect(kit.state.prefs.quietHours.start).toBe('22:30'));
    expect(kit.state.prefs.quietHours.timeZone).toBe(
      Intl.DateTimeFormat().resolvedOptions().timeZone,
    );
    expect(screen.getByTestId('pref-quiet-zone')).toBeTruthy();
  });

  it('pausa y reanuda', async () => {
    const kit = setup();
    await render(<SettingsScreen />, kit);
    await fireEvent.press(await screen.findByTestId('pref-pause-8'));
    expect(await screen.findByTestId('pref-paused')).toHaveTextContent(/hasta las \d\d:\d\d/);
    await fireEvent.press(screen.getByTestId('pref-resume'));
    await waitFor(() => expect(screen.queryByTestId('pref-paused')).toBeNull());
    expect(requests(kit.api, 'PUT /me/notification-preferences/pause').map((c) => c.body)).toEqual([
      { hours: 8 },
      { hours: 0 },
    ]);
  });

  it('activar pide el permiso solo al pulsar y registra el dispositivo', async () => {
    const kit = setup();
    await render(<SettingsScreen />, kit);
    const button = await screen.findByTestId('push-activate');
    expect(native.requestPermissionsAsync).not.toHaveBeenCalled();
    native.getPermissionsAsync.mockResolvedValue({
      status: 'granted',
      granted: true,
      canAskAgain: true,
    } as never);
    await fireEvent.press(button);
    await waitFor(() => expect(requests(kit.api, 'PUT /me/devices')).toHaveLength(1));
    expect(native.requestPermissionsAsync).toHaveBeenCalledTimes(1);
  });

  it('permiso denegado: explica Ajustes', async () => {
    native.getPermissionsAsync.mockResolvedValue({
      status: 'denied',
      granted: false,
      canAskAgain: false,
    } as never);
    await render(<SettingsScreen />, setup());
    expect(await screen.findByTestId('push-open-settings')).toBeTruthy();
    expect(screen.queryByTestId('push-activate')).toBeNull();
  });

  it('sin projectId: la versión no puede recibir push', async () => {
    mockProjectId = undefined;
    await render(<SettingsScreen />, setup());
    expect(await screen.findByText(/no puede recibir notificaciones push/)).toBeTruthy();
  });

  it('el servidor sin push lo dice', async () => {
    await render(<SettingsScreen />, setup({ pushAvailable: false }));
    expect(await screen.findByText('El servidor aún no envía notificaciones push.')).toBeTruthy();
  });
});

describe('tarjeta contextual', () => {
  it('aparece una sola vez y se recuerda al descartarla', async () => {
    const kit = setup();
    const view = await render(<PushPrompt />, kit);
    await fireEvent.press(await screen.findByTestId('push-prompt-dismiss'));
    expect(screen.queryByTestId('push-prompt')).toBeNull();
    expect(native.requestPermissionsAsync).not.toHaveBeenCalled();
    const stored = await AsyncStorage.getItem(`cupii.scope.${ACCOUNT_A.id}.push.prompt.v1`);
    expect(stored).toBe('1');
    await view.unmount();
  });
});

describe('PushBridge', () => {
  const response = (id: string, data: unknown) =>
    ({ notification: { request: { identifier: id, content: { data } } } }) as never;
  const good = {
    v: 1,
    nid: NID(1),
    kind: 'match.new',
    target: 'connection',
    ref: NID(77),
  };

  it('registra al iniciar sesión sin pedir el permiso', async () => {
    native.getPermissionsAsync.mockResolvedValue({
      status: 'granted',
      granted: true,
      canAskAgain: true,
    } as never);
    const kit = setup();
    await render(<PushBridge />, kit);
    await waitFor(() => expect(requests(kit.api, 'PUT /me/devices')).toHaveLength(1));
    expect(native.requestPermissionsAsync).not.toHaveBeenCalled();
  });

  it('arranque en frío: marca leída y navega', async () => {
    native.getLastNotificationResponseAsync.mockResolvedValue(response('r1', good));
    const kit = setup({ items: [notification(1)] });
    await render(<PushBridge />, kit);
    await waitFor(() => expect(mockPush).toHaveBeenCalledWith(`/connections/${NID(77)}`));
    expect(mockPush).toHaveBeenCalledTimes(1);
    expect(requests(kit.api, `PUT /me/notifications/${NID(1)}/read`)).toHaveLength(1);
    expect(native.clearLastNotificationResponseAsync).toHaveBeenCalled();
  });

  it('en segundo plano: una respuesta duplicada se trata una vez; datos inválidos abren el centro', async () => {
    const kit = setup();
    await render(<PushBridge />, kit);
    const listener = native.addNotificationResponseReceivedListener.mock.calls[0]![0];
    await waitFor(() => expect(requests(kit.api, 'GET /me/profile').length).toBeGreaterThan(0));
    await act(async () => listener(response('r2', { v: 9 })));
    await waitFor(() => expect(mockPush).toHaveBeenCalledWith('/notifications'));
    await act(async () => listener(response('r2', { v: 9 })));
    expect(mockPush).toHaveBeenCalledTimes(1);
  });

  it('en primer plano: los mensajes sin banner, el resto con banner', async () => {
    await render(<PushBridge />, setup());
    const handler = native.setNotificationHandler.mock.calls[0]![0]!.handleNotification;
    const run = (kind: string) => handler({ request: { content: { data: { kind } } } } as never);
    expect((await run('chat.message')).shouldShowBanner).toBe(false);
    expect((await run('match.new')).shouldShowBanner).toBe(true);
  });

  it('sin sesión descarta la respuesta', async () => {
    native.getLastNotificationResponseAsync.mockResolvedValue(response('r3', good));
    await renderWithProviders(<PushBridge />, {
      auth: { status: 'signedOut', scope: null },
      repositories: createMockRepositories({ latencyMs: 0 }),
    });
    await waitFor(() => expect(native.clearLastNotificationResponseAsync).toHaveBeenCalled());
    expect(mockPush).not.toHaveBeenCalled();
  });
});
