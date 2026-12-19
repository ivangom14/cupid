import { act, fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { Image } from 'react-native';
import { fireGestureHandler, getByGestureTestId } from 'react-native-gesture-handler/jest-utils';

import { createApiRepositories } from '@/data/api';
import { AuthError } from '@/domain/auth/types';
import { setDecisionRetryDelaysForTests } from '@/features/connections/decisionQueue';
import { createFakeApi, type FakeApi } from '@/test/fakeApi';
import { fakeRec, installFakeConnections, type FakeConnections } from '@/test/fakeConnections';
import { renderWithProviders } from '@/test/utils';

import { RecommendationsScreen } from './RecommendationsScreen';

const mockPush = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({ replace: jest.fn(), push: mockPush, back: jest.fn(), canGoBack: () => true }),
}));

const ACCOUNT = { kind: 'account', accountId: 'acc-a' } as const;

function setup(init: Parameters<typeof installFakeConnections>[1] = {}) {
  const api = createFakeApi();
  const server = installFakeConnections(api, {
    recs: [fakeRec('r1', 'Lucía'), fakeRec('r2', 'Marta'), fakeRec('r3', 'Irene')],
    ...init,
  });
  const repositories = createApiRepositories(api.transport);
  return { api, server, repositories };
}
const show = (repositories: ReturnType<typeof setup>['repositories'], active = true) =>
  renderWithProviders(<RecommendationsScreen active={active} />, {
    auth: { status: 'signedIn', scope: ACCOUNT },
    repositories,
  });
const press = async (name: string | RegExp) =>
  await fireEvent.press(screen.getByRole('button', { name }));
const actions = () => within(screen.getByTestId('rec-actions'));
const calls = (api: FakeApi, match: string) =>
  api.calls.filter((c) => `${c.method} ${c.path}`.startsWith(match));

describe('«Para ti» con recomendaciones reales', () => {
  beforeEach(() => {
    setDecisionRetryDelaysForTests([0, 0]);
    mockPush.mockClear();
    jest.spyOn(Image, 'prefetch').mockImplementation(() => Promise.resolve(true));
  });
  afterEach(() => {
    setDecisionRetryDelaysForTests(null);
    jest.restoreAllMocks();
  });

  it('shows the first real recommendation with community origin, no numbers and no demo data', async () => {
    const { api, repositories } = setup();
    await show(repositories);
    const card = await screen.findByTestId('rec-r1');
    expect(within(card).getByText('Lucía, 31')).toBeTruthy();
    expect(within(card).getByText('Los Cupidos creen que podríais encajar')).toBeTruthy();
    expect(within(card).getByText('Senderismo')).toBeTruthy();
    expect(screen.queryByTestId('rec-r2')).toBeNull();
    expect(screen.queryByText('Demo')).toBeNull();
    expect(screen.queryByText(/\d+ Cupidos|%| km/)).toBeNull();
    expect(screen.queryByText(/le gustas|rechaz|te han|Flechazos/i)).toBeNull();
    expect(screen.getByRole('tab', { name: 'Nuevas, 3' })).toBeTruthy();
    expect(calls(api, 'GET /recommendations')).toHaveLength(1);
    // El servidor registra que se mostró (solo métricas).
    await waitFor(() => expect(calls(api, 'POST /recommendations/r1/view')).toHaveLength(1));
  });

  it('«Me interesa» is confirmed only by the receipt and is never a match', async () => {
    const { api, repositories, server } = setup();
    const gate = api.hold('POST /recommendations/r1/decision');
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    // Sin recibo todavía: ni aviso de confirmación ni celebración.
    expect(screen.queryByText(/Te interesa/)).toBeNull();
    await act(async () => gate.release());
    expect(
      await screen.findByText('Te interesa Lucía · Le avisaremos si también le interesas'),
    ).toBeTruthy();
    expect(server.recs[0]!.state).toBe('interested');
    expect(await screen.findByTestId('rec-r2')).toBeTruthy();
    expect(screen.queryByTestId('match-moment')).toBeNull();
    expect(screen.queryByText('¡Habéis conectado!')).toBeNull();
    const body = calls(api, 'POST /recommendations/r1/decision')[0]!.body as {
      decision: string;
      operationId: string;
    };
    expect(body.decision).toBe('interested');
    expect(body.operationId).toBeTruthy();
  });

  it('decides by swipe and ignores a double tap (one request)', async () => {
    const { api, repositories } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await act(async () => {
      fireGestureHandler(getByGestureTestId('recommendation-swipe-pan'), [
        { translationX: -300, velocityX: -200 },
      ]);
    });
    expect(await screen.findByTestId('rec-r2')).toBeTruthy();
    expect(calls(api, 'POST /recommendations/r1/decision')).toHaveLength(1);
    expect(
      (calls(api, 'POST /recommendations/r1/decision')[0]!.body as { decision: string }).decision,
    ).toBe('declined');
    const gate = api.hold('POST /recommendations/r2/decision');
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    await fireEvent.press(actions().getByRole('button', { name: 'Descartar' }));
    await act(async () => gate.release());
    await screen.findByTestId('rec-r3');
    expect(calls(api, 'POST /recommendations/r2/decision')).toHaveLength(1);
    expect(calls(api, 'POST /recommendations/r3/decision')).toHaveLength(0);
  });

  it('«Deshacer» appears only while the server allows it and calls undo', async () => {
    const { api, repositories, server } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(actions().getByRole('button', { name: 'Descartar' }));
    await screen.findByTestId('rec-r2');
    await press('Deshacer');
    expect(await screen.findByTestId('rec-r1')).toBeTruthy();
    expect(calls(api, 'POST /recommendations/r1/undo')).toHaveLength(1);
    expect(server.recs[0]!.state).toBe('pending');
  });

  it('hides «Deshacer» once the server says the window is closed', async () => {
    const { repositories, server } = setup();
    server.undoWindowOpen = false;
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(actions().getByRole('button', { name: 'Descartar' }));
    expect(await screen.findByText('Lucía pasa a Revisadas')).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Deshacer' })).toBeNull());
  });

  it('Revisadas offers «Retirar interés» and «Recuperar» only when the server allows them', async () => {
    const { api, repositories, server } = setup({
      recs: [
        fakeRec('r1', 'Lucía'),
        fakeRec('r2', 'Marta', { state: 'interested' }),
        fakeRec('r3', 'Irene', { state: 'declined' }),
        fakeRec('r4', 'Eva', { state: 'declined', undoable: true }),
      ],
    });
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(screen.getByRole('tab', { name: /Revisadas/ }));
    const interested = await screen.findByTestId('reviewed-r2');
    expect(
      within(interested).getByText('Te interesa · Le avisaremos si también le interesas'),
    ).toBeTruthy();
    expect(within(interested).queryByText(/En la demo/)).toBeNull();
    // Declinada sin ventana: se puede recuperar; con ventana abierta, se deshace.
    expect(
      within(screen.getByTestId('reviewed-r3')).getByRole('button', { name: /Recuperar/ }),
    ).toBeTruthy();
    // Sin «Me interesa» directo sobre una descartada (hay que recuperarla primero).
    expect(screen.queryByRole('button', { name: /^Me interesa/ })).toBeNull();
    await fireEvent.press(within(interested).getByRole('button', { name: /Retirar interés/ }));
    await waitFor(() => expect(screen.queryByTestId('reviewed-r2')).toBeNull());
    expect(calls(api, 'POST /recommendations/r2/withdraw')).toHaveLength(1);
    await fireEvent.press(
      within(screen.getByTestId('reviewed-r3')).getByRole('button', { name: /Recuperar/ }),
    );
    await waitFor(() => expect(screen.queryByTestId('reviewed-r3')).toBeNull());
    expect(calls(api, 'POST /recommendations/r3/recover')).toHaveLength(1);
    // La cuarta se deshace con `undo` (su ventana sigue abierta).
    await fireEvent.press(
      within(screen.getByTestId('reviewed-r4')).getByRole('button', { name: /Recuperar/ }),
    );
    await waitFor(() => expect(calls(api, 'POST /recommendations/r4/undo')).toHaveLength(1));
    expect(server.recs.find((r) => r.id === 'r4')!.state).toBe('pending');
  });

  it('celebrates only when the server created the match: both photos, once, no messages', async () => {
    const { api, repositories, server } = setup();
    server.recs[0]!.otherInterested = true;
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    expect(await screen.findByText('¡Habéis conectado!')).toBeTruthy();
    expect(screen.getByText('La comunidad os vio encajar.')).toBeTruthy();
    expect(await screen.findByTestId('match-photo-other')).toBeTruthy();
    expect(screen.getByTestId('match-photo-mine')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /mensaje|chat/i })).toBeNull();
    await waitFor(() => expect(server.celebratedCalls).toEqual(['m-r1']));
    await press('Seguir descubriendo');
    await waitFor(() => expect(screen.queryByText('¡Habéis conectado!')).toBeNull());
    // No vuelve a celebrarse ni al refrescar el feed.
    await act(async () => {
      await new Promise((r) => setTimeout(r, 30));
    });
    expect(screen.queryByText('¡Habéis conectado!')).toBeNull();
    expect(calls(api, 'POST /matches/m-r1/celebrated')).toHaveLength(1);
  });

  it('«Ver conexión» opens the connection', async () => {
    const { repositories, server } = setup();
    server.recs[0]!.otherInterested = true;
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    await screen.findByText('¡Habéis conectado!');
    await waitFor(() => expect(screen.getByRole('button', { name: 'Ver conexión' })).toBeTruthy());
    await press('Ver conexión');
    expect(mockPush).toHaveBeenCalledWith('/connections/m-r1');
  });

  it('shows a pending celebration when the app opens (celebrate: true), and only once', async () => {
    const { api, repositories, server } = setup({
      matches: [{ id: 'm9', name: 'Carla', status: 'active', celebrate: true }],
    });
    await show(repositories);
    expect(await screen.findByText('¡Habéis conectado!')).toBeTruthy();
    expect(screen.getByText(/Carla/)).toBeTruthy();
    await waitFor(() => expect(server.celebratedCalls).toEqual(['m9']));
    await press('Seguir descubriendo');
    await act(async () => {
      await new Promise((r) => setTimeout(r, 30));
    });
    expect(screen.queryByText('¡Habéis conectado!')).toBeNull();
    expect(calls(api, 'POST /matches/m9/celebrated')).toHaveLength(1);
  });

  it('a recommendation that expired meanwhile shows a notice and moves to the next', async () => {
    const { repositories, server } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    server.recs[0]!.gone = 'recommendation_expired';
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    expect(await screen.findByText('Esta propuesta ya no está disponible.')).toBeTruthy();
    expect(await screen.findByTestId('rec-r2')).toBeTruthy();
    await waitFor(() => expect(screen.queryByTestId('rec-r1')).toBeNull());
  });

  it('a network failure brings the card back with a notice and no confirmation', async () => {
    const { api, repositories, server } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    for (let i = 0; i < 4; i += 1) {
      api.failNext('POST /recommendations/r1/decision', new AuthError({ kind: 'network' }));
    }
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    expect(
      await screen.findByText('Sin conexión con el servidor. Inténtalo de nuevo.'),
    ).toBeTruthy();
    expect(screen.getByTestId('rec-r1')).toBeTruthy();
    expect(screen.queryByText(/Te interesa/)).toBeNull();
    expect(server.recs[0]!.state).toBe('pending');
    // Reintentar con la misma tarjeta funciona (mismo `operationId`).
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    expect(await screen.findByText(/Te interesa Lucía/)).toBeTruthy();
    const ids = calls(api, 'POST /recommendations/r1/decision').map(
      (c) => (c.body as { operationId: string }).operationId,
    );
    expect(new Set(ids).size).toBe(1);
  });

  it('natural empty state, with a manual check, when nobody is recommended yet', async () => {
    const { api, repositories } = setup({ recs: [] });
    await show(repositories);
    expect(
      await screen.findByText('Los Cupidos están descubriendo nuevas conexiones para ti'),
    ).toBeTruthy();
    await press('Comprobar de nuevo');
    await waitFor(() => expect(calls(api, 'GET /recommendations')).toHaveLength(2));
  });

  it.each([
    ['not_seeking', 'Activa «Busco pareja» para recibir propuestas', 'Ir a mi perfil'],
    ['profile_incomplete', 'Completa tu perfil para recibir propuestas', 'Completar mi perfil'],
    ['consent_required', 'Falta tu consentimiento para recibir propuestas', 'Ir a mi perfil'],
  ] as const)(
    'eligibility %s is a natural state with a way forward',
    async (eligibility, title, action) => {
      const { repositories, server } = setup();
      server.eligibility = eligibility;
      await show(repositories);
      expect(await screen.findByText(title)).toBeTruthy();
      expect(screen.queryByText(/descubriendo nuevas conexiones/)).toBeNull();
      expect(screen.queryByTestId('rec-actions')).toBeNull();
      await press(action);
      expect(mockPush).toHaveBeenCalledWith('/profile');
    },
  );

  it('shows an error with a retry and recovers', async () => {
    const { api, repositories } = setup();
    api.failNext('GET /recommendations', new AuthError({ kind: 'network' }));
    await show(repositories);
    expect(await screen.findByText('No hemos podido cargar los datos')).toBeTruthy();
    await press('Reintentar');
    expect(await screen.findByTestId('rec-r1')).toBeTruthy();
  });

  it('opens the full profile without distance and with the same decisions', async () => {
    const { repositories } = setup();
    await show(repositories);
    const card = await screen.findByTestId('rec-r1');
    await fireEvent.press(within(card).getByRole('button', { name: 'Ver perfil completo' }));
    const sheet = await screen.findByTestId('profile-detail-sheet');
    expect(within(sheet).queryByText(/km de ti/)).toBeNull();
    await fireEvent.press(within(sheet).getByRole('button', { name: 'Descartar' }));
    await waitFor(() => expect(screen.queryByTestId('rec-r1')).toBeNull());
  });
});

describe('«Para ti» sin cuenta (demo)', () => {
  it('uses the local data only: no connections repository, no API calls, labelled Demo', async () => {
    const { api } = setup();
    await renderWithProviders(<RecommendationsScreen />);
    expect((await screen.findAllByText('Demo')).length).toBeGreaterThan(0);
    expect(await screen.findByText(/Cupidos creen que encajáis/)).toBeTruthy();
    expect(api.calls).toHaveLength(0);
    expect(screen.queryByText('Los Cupidos creen que podríais encajar')).toBeNull();
  });
});

export type { FakeConnections };
