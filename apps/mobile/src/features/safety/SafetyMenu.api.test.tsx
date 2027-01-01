// Fase 8: bloquear y denunciar desde Cupido, «Para ti» y «Mis conexiones» (cuentas, API falsa).
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { Image } from 'react-native';

import { createApiRepositories } from '@/data/api';
import { ConnectionDetailScreen } from '@/features/connections/ConnectionDetailScreen';
import { AssignmentScreen } from '@/features/cupid/AssignmentScreen';
import { setRetryDelaysForTests } from '@/features/cupid/evaluationQueue';
import { setDecisionRetryDelaysForTests } from '@/features/connections/decisionQueue';
import { RecommendationsScreen } from '@/features/recommendations/RecommendationsScreen';
import { apiError, assignment, createFakeApi, type FakeApi } from '@/test/fakeApi';
import { fakeRec, installFakeConnections } from '@/test/fakeConnections';
import { installFakeSafety } from '@/test/fakeSafety';
import { renderWithProviders } from '@/test/utils';

const mockReplace = jest.fn();
const mockPush = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({
    replace: mockReplace,
    push: mockPush,
    back: jest.fn(),
    canGoBack: () => true,
  }),
  router: { push: (p: string) => mockPush(p), replace: (p: string) => mockReplace(p) },
}));

const ACCOUNT = { kind: 'account', accountId: 'acc-a' } as const;
const signedIn = { status: 'signedIn', scope: ACCOUNT } as const;
const sheet = () => within(screen.getByTestId('safety-sheet'));
const calls = (api: FakeApi, match: string) =>
  api.calls.filter((c) => `${c.method} ${c.path}`.startsWith(match));

beforeEach(() => {
  mockReplace.mockClear();
  mockPush.mockClear();
  setDecisionRetryDelaysForTests([]);
  setRetryDelaysForTests([]);
  jest.spyOn(Image, 'prefetch').mockImplementation(() => Promise.resolve(true));
});
afterEach(() => jest.restoreAllMocks());

describe('Para ti', () => {
  function setup() {
    const api = createFakeApi();
    const connections = installFakeConnections(api, {
      recs: [fakeRec('r1', 'Lucía'), fakeRec('r2', 'Marta')],
    });
    const safety = installFakeSafety(api, {
      names: { r1: 'Lucía' },
      categories: {
        recommendation: ['fake_profile', 'harassment', 'scam', 'other'],
        match: ['harassment'],
      },
      onBlock: (t) => {
        connections.recs = connections.recs.filter((r) => r.id !== t.id);
      },
    });
    const repositories = createApiRepositories(api.transport);
    return { api, connections, safety, repositories };
  }
  const show = (repositories: ReturnType<typeof setup>['repositories']) =>
    renderWithProviders(<RecommendationsScreen />, { auth: signedIn, repositories });

  it('blocks: explains the effects, sends one idempotent request and removes the card on close', async () => {
    const { api, safety, repositories } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(screen.getByTestId('rec-safety-menu'));
    // La tarjeta no se toca: el menú vive en la cabecera.
    await fireEvent.press(sheet().getByTestId('safety-block'));
    expect(sheet().getByText('¿Bloquear a Lucía?')).toBeTruthy();
    const effects = within(screen.getByTestId('block-effects'));
    expect(effects.getByText(/No podréis ser propuestos el uno al otro ni conectar/)).toBeTruthy();
    expect(effects.getByText(/Si teníais una conexión, termina/)).toBeTruthy();
    expect(effects.getByText(/No le avisaremos/)).toBeTruthy();
    expect(effects.getByText(/desbloquear cuando quieras en el Centro de seguridad/)).toBeTruthy();
    expect(effects.getByText(/no restaura nada/)).toBeTruthy();
    expect(calls(api, 'POST /safety/blocks')).toHaveLength(0);

    await fireEvent.press(sheet().getByTestId('block-confirm'));
    expect(await screen.findByText('Has bloqueado a Lucía')).toBeTruthy();
    expect(safety.blockRequests).toHaveLength(1);
    const req = safety.blockRequests[0]!;
    expect(req.target).toEqual({ kind: 'recommendation', id: 'r1' });
    expect(req.operationId).toMatch(/[0-9a-f-]{36}/);
    // Sigue la confirmación (no se desmonta): la tarjeta se retira al cerrar.
    expect(screen.getByTestId('rec-r1')).toBeTruthy();
    await fireEvent.press(sheet().getByTestId('block-finish'));
    expect(await screen.findByTestId('rec-r2')).toBeTruthy();
    expect(screen.queryByTestId('rec-r1')).toBeNull();
    // Se recupera el estado real del servidor.
    await waitFor(() => expect(calls(api, 'GET /recommendations').length).toBeGreaterThan(1));
    expect(screen.queryByText(/te han bloqueado/i)).toBeNull();
  });

  it('keeps the same operationId when the request fails and is retried', async () => {
    const { api, safety, repositories } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(screen.getByTestId('rec-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-block'));
    api.failNext('POST /safety/blocks', apiError(429, 'rate_limited'));
    await fireEvent.press(sheet().getByTestId('block-confirm'));
    expect(await screen.findByText(/Vas muy deprisa/)).toBeTruthy();
    await fireEvent.press(sheet().getByTestId('block-confirm'));
    expect(await screen.findByText('Has bloqueado a Lucía')).toBeTruthy();
    const sent = calls(api, 'POST /safety/blocks').map(
      (c) => (c.body as { operationId: string }).operationId,
    );
    expect(sent).toHaveLength(2);
    expect(sent[0]).toBe(sent[1]);
    expect(safety.blockRequests).toHaveLength(1);
  });

  it('reports step by step with the reasons of its target kind, then offers (not forces) blocking', async () => {
    const { api, safety, repositories } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(screen.getByTestId('rec-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-report'));
    expect(sheet().getByText('Denunciar a Lucía')).toBeTruthy();
    // Solo las categorías del tipo de objetivo, con etiquetas en español.
    expect(await sheet().findByText('Perfil falso o suplantación')).toBeTruthy();
    expect(sheet().getByText('Acoso o insistencia')).toBeTruthy();
    expect(sheet().getByText('Estafa o petición de dinero')).toBeTruthy();
    expect(sheet().queryByText('Amenazas')).toBeNull();
    expect(sheet().getByTestId('report-next')).toBeDisabled();
    await fireEvent.press(sheet().getByRole('radio', { name: 'Acoso o insistencia' }));
    await fireEvent.press(sheet().getByTestId('report-next'));
    // Detalle opcional con contador (≤ 1000).
    const field = sheet().getByTestId('report-description');
    await fireEvent.changeText(field, 'Insiste mucho');
    expect(sheet().getByText('13/1000')).toBeTruthy();
    await fireEvent.press(sheet().getByTestId('report-review'));
    const summary = within(screen.getByTestId('report-summary'));
    expect(summary.getByText('Lucía')).toBeTruthy();
    expect(summary.getByText('Acoso o insistencia')).toBeTruthy();
    expect(summary.getByText('Insiste mucho')).toBeTruthy();
    expect(calls(api, 'POST /reports')).toHaveLength(0);
    await fireEvent.press(sheet().getByTestId('report-send'));
    expect(await screen.findByText('Hemos recibido tu denuncia')).toBeTruthy();
    expect(safety.reportRequests).toHaveLength(1);
    expect(safety.reportRequests[0]).toMatchObject({
      target: { kind: 'recommendation', id: 'r1' },
      category: 'harassment',
      description: 'Insiste mucho',
    });
    expect(screen.getByText(/llama al 112/)).toBeTruthy();
    expect(screen.getByText('¿Quieres bloquear a Lucía?')).toBeTruthy();
    // Denunciar no bloquea ni retira nada por sí solo.
    expect(safety.blockRequests).toHaveLength(0);
    await fireEvent.press(sheet().getByTestId('report-finish'));
    expect(screen.getByTestId('rec-r1')).toBeTruthy();
    expect(safety.blockRequests).toHaveLength(0);
  });

  it('can block right after reporting', async () => {
    const { safety, repositories } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(screen.getByTestId('rec-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-report'));
    await fireEvent.press(
      await sheet().findByRole('radio', { name: 'Estafa o petición de dinero' }),
    );
    await fireEvent.press(sheet().getByTestId('report-next'));
    await fireEvent.press(sheet().getByTestId('report-review'));
    await fireEvent.press(sheet().getByTestId('report-send'));
    await fireEvent.press(await sheet().findByTestId('report-then-block'));
    expect(await screen.findByText('Has bloqueado a Lucía')).toBeTruthy();
    expect(safety.reportRequests[0]!.description).toBeUndefined();
    expect(safety.blockRequests).toHaveLength(1);
    await fireEvent.press(sheet().getByTestId('block-finish'));
    expect(await screen.findByTestId('rec-r2')).toBeTruthy();
  });

  it('cancels the report at any step without sending anything', async () => {
    const { api, repositories } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    for (const stepsBeforeCancel of [0, 1, 2]) {
      await fireEvent.press(screen.getByTestId('rec-safety-menu'));
      await fireEvent.press(sheet().getByTestId('safety-report'));
      if (stepsBeforeCancel >= 1) {
        await fireEvent.press(await sheet().findByRole('radio', { name: 'Acoso o insistencia' }));
        await fireEvent.press(sheet().getByTestId('report-next'));
      }
      if (stepsBeforeCancel >= 2) await fireEvent.press(sheet().getByTestId('report-review'));
      await fireEvent.press(sheet().getByTestId('safety-sheet-close'));
      await waitFor(() => expect(screen.queryByTestId('safety-sheet')).toBeNull());
    }
    expect(calls(api, 'POST /reports')).toHaveLength(0);
    expect(calls(api, 'POST /safety/blocks')).toHaveLength(0);
    expect(screen.getByTestId('rec-r1')).toBeTruthy();
  });

  it('blocks from the profile sheet (detail) too', async () => {
    const { safety, repositories } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(screen.getByRole('button', { name: 'Ver perfil completo' }));
    await fireEvent.press(await screen.findByTestId('rec-detail-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-block'));
    await fireEvent.press(sheet().getByTestId('block-confirm'));
    expect(await screen.findByText('Has bloqueado a Lucía')).toBeTruthy();
    await fireEvent.press(sheet().getByTestId('block-finish'));
    await waitFor(() => expect(screen.queryByTestId('profile-detail-sheet')).toBeNull());
    expect(safety.blockRequests[0]!.target).toEqual({ kind: 'recommendation', id: 'r1' });
    expect(await screen.findByTestId('rec-r2')).toBeTruthy();
  });

  it('shows a generic notice (never a reason) when the person is no longer available', async () => {
    const { api, repositories } = setup();
    await show(repositories);
    await screen.findByTestId('rec-r1');
    await fireEvent.press(screen.getByTestId('rec-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-block'));
    api.failNext('POST /safety/blocks', apiError(404, 'target_not_found'));
    await fireEvent.press(sheet().getByTestId('block-confirm'));
    expect(await screen.findByText('Esta persona ya no está disponible.')).toBeTruthy();
  });

  it('shows its own message when the account is restricted from receiving proposals', async () => {
    const { connections, repositories } = setup();
    connections.eligibility = 'restricted';
    await show(repositories);
    expect(await screen.findByText('Ahora mismo no puedes recibir propuestas')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Ver mis medidas' }));
    expect(mockPush).toHaveBeenCalledWith('/safety/measures');
  });
});

describe('Cupido', () => {
  function setup() {
    const api = createFakeApi();
    api.cupid = {
      ...api.cupid,
      pool: ['a1', 'a2', 'a3'].map((id) => assignment(id, [`Ana${id}`, `Beto${id}`])),
    };
    const safety = installFakeSafety(api, {
      categories: { assignment_member: ['fake_profile', 'harassment', 'other'] },
      onBlock: (t) => {
        api.cupid.open = api.cupid.open.filter((a) => a.id !== t.id);
      },
      onReport: (t) => {
        api.cupid.open = api.cupid.open.filter((a) => a.id !== t.id);
      },
    });
    return { api, safety, repositories: createApiRepositories(api.transport) };
  }
  const show = (repositories: ReturnType<typeof setup>['repositories']) =>
    renderWithProviders(<AssignmentScreen />, { auth: signedIn, repositories });

  it('offers the mod-2 reasons the server allows and sends the chosen one', async () => {
    const { safety, repositories } = setup();
    safety.categories = {
      assignment_member: [
        'impersonation',
        'extortion',
        'non_consensual_intimate',
        'child_sexual_exploitation',
      ],
    };
    await show(repositories);
    await screen.findByText(/^Anaa1, \d+/);
    await fireEvent.press(screen.getByTestId('pair-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-report'));
    await fireEvent.press(sheet().getByRole('button', { name: 'Denunciar a Anaa1' }));
    for (const name of [
      'Suplantación de identidad',
      'Extorsión o chantaje',
      'Contenido sexual sin consentimiento',
    ]) {
      expect(await sheet().findByRole('radio', { name })).toBeTruthy();
    }
    await fireEvent.press(sheet().getByRole('radio', { name: 'Explotación sexual de menores' }));
    await fireEvent.press(sheet().getByTestId('report-next'));
    await fireEvent.press(sheet().getByTestId('report-review'));
    await fireEvent.press(sheet().getByTestId('report-send'));
    expect(await sheet().findByText('Hemos recibido tu denuncia')).toBeTruthy();
    expect(safety.reportRequests[0]!.category).toBe('child_sexual_exploitation');
  });

  it('asks WHICH person of the pair by name, blocks that one and advances without a vote', async () => {
    const { api, safety, repositories } = setup();
    await show(repositories);
    expect(await screen.findByText(/^Anaa1, \d+/)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('pair-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-block'));
    expect(sheet().getByText('Bloquear: ¿a quién?')).toBeTruthy();
    expect(sheet().getByRole('button', { name: 'Bloquear a Anaa1' })).toBeTruthy();
    await fireEvent.press(sheet().getByRole('button', { name: 'Bloquear a Betoa1' }));
    expect(sheet().getByText('¿Bloquear a Betoa1?')).toBeTruthy();
    expect(sheet().getByText(/Saldrás de esta pareja sin que cuente como voto/)).toBeTruthy();
    await fireEvent.press(sheet().getByTestId('block-confirm'));
    expect(await screen.findByText('Has bloqueado a Betoa1')).toBeTruthy();
    expect(safety.blockRequests[0]!.target).toEqual({
      kind: 'assignment_member',
      id: 'a1',
      side: 'b',
    });
    await fireEvent.press(sheet().getByTestId('block-finish'));
    expect(await screen.findByText(/^Anaa2, \d+/)).toBeTruthy();
    expect(screen.queryByText(/^Anaa1, \d+/)).toBeNull();
    // Sin voto: ninguna evaluación ni contador.
    expect(api.cupid.evaluations).toHaveLength(0);
    expect(calls(api, 'POST /cupid/assignments/a1/evaluation')).toHaveLength(0);
  });

  it('reports person A of the pair and leaves the pair without a vote', async () => {
    const { api, safety, repositories } = setup();
    await show(repositories);
    await screen.findByText(/^Anaa1, \d+/);
    await fireEvent.press(screen.getByTestId('pair-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-report'));
    await fireEvent.press(sheet().getByRole('button', { name: 'Denunciar a Anaa1' }));
    expect(sheet().getByText('Denunciar a Anaa1')).toBeTruthy();
    await fireEvent.press(
      await sheet().findByRole('radio', { name: 'Perfil falso o suplantación' }),
    );
    await fireEvent.press(sheet().getByTestId('report-next'));
    await fireEvent.press(sheet().getByTestId('report-review'));
    await fireEvent.press(sheet().getByTestId('report-send'));
    expect(await screen.findByText('Hemos recibido tu denuncia')).toBeTruthy();
    expect(screen.getByText('Has salido de esta pareja sin votar.')).toBeTruthy();
    expect(safety.reportRequests[0]!.target).toEqual({
      kind: 'assignment_member',
      id: 'a1',
      side: 'a',
    });
    await fireEvent.press(sheet().getByTestId('report-finish'));
    expect(await screen.findByText(/^Anaa2, \d+/)).toBeTruthy();
    expect(api.cupid.evaluations).toHaveLength(0);
    expect(safety.blockRequests).toHaveLength(0);
  });

  it('pauses the voting shortcuts while the sheet is open', async () => {
    const { api, repositories } = setup();
    await show(repositories);
    await screen.findByText(/^Anaa1, \d+/);
    await fireEvent.press(screen.getByTestId('pair-safety-menu'));
    expect(screen.getByTestId('safety-sheet')).toBeTruthy();
    await act(async () => undefined);
    expect(api.cupid.evaluations).toHaveLength(0);
  });
});

describe('Mis conexiones', () => {
  function setup() {
    const api = createFakeApi();
    const connections = installFakeConnections(api, {
      matches: [{ id: 'm1', name: 'Lucía', status: 'active', celebrate: false }],
    });
    const safety = installFakeSafety(api, {
      names: { m1: 'Lucía' },
      onBlock: (t) => {
        connections.matches = connections.matches.map((m) =>
          m.id === t.id ? { ...m, status: 'ended' } : m,
        );
      },
    });
    return { api, safety, repositories: createApiRepositories(api.transport) };
  }
  const show = (repositories: ReturnType<typeof setup>['repositories']) =>
    renderWithProviders(<ConnectionDetailScreen id="m1" />, { auth: signedIn, repositories });

  it('blocks from the connection detail: connection ends and the list is shown', async () => {
    const { safety, repositories } = setup();
    await show(repositories);
    await screen.findByTestId('connection-detail');
    await fireEvent.press(screen.getByTestId('connection-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-block'));
    await fireEvent.press(sheet().getByTestId('block-confirm'));
    expect(await screen.findByText('Has bloqueado a Lucía')).toBeTruthy();
    expect(safety.blockRequests[0]!.target).toEqual({ kind: 'match', id: 'm1' });
    expect(mockReplace).not.toHaveBeenCalled();
    await fireEvent.press(sheet().getByTestId('block-finish'));
    expect(mockReplace).toHaveBeenCalledWith('/connections');
  });

  it('keeps «Finalizar conexión» (existing) reachable from the menu and as its own button', async () => {
    const { repositories } = setup();
    await show(repositories);
    await screen.findByTestId('connection-detail');
    await fireEvent.press(screen.getByTestId('connection-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-end-connection'));
    expect(await screen.findByTestId('end-confirm')).toBeTruthy();
    expect(screen.queryByTestId('safety-sheet')).toBeNull();
  });

  it('reports a connection', async () => {
    const { safety, repositories } = setup();
    await show(repositories);
    await screen.findByTestId('connection-detail');
    await fireEvent.press(screen.getByTestId('connection-safety-menu'));
    await fireEvent.press(sheet().getByTestId('safety-report'));
    await fireEvent.press(await sheet().findByRole('radio', { name: 'Acoso o insistencia' }));
    await fireEvent.press(sheet().getByTestId('report-next'));
    await fireEvent.press(sheet().getByTestId('report-review'));
    await fireEvent.press(sheet().getByTestId('report-send'));
    expect(await screen.findByText('Hemos recibido tu denuncia')).toBeTruthy();
    expect(safety.reportRequests[0]!.target).toEqual({ kind: 'match', id: 'm1' });
  });
});
