import { act, fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import { createApiRepositories } from '@/data/api';
import { createMockRepositories } from '@/data/mock';
import { AuthError } from '@/domain/auth/types';
import { ConnectionDetailScreen } from '@/features/connections/ConnectionDetailScreen';
import { ProfileScreen } from '@/features/profile/ProfileScreen';
import { apiError, createFakeApi } from '@/test/fakeApi';
import { installFakeConnections } from '@/test/fakeConnections';
import { installFakeRewards } from '@/features/rewards/testKit';
import { renderWithProviders } from '@/test/utils';

import { BadgesScreen } from './BadgesScreen';
import { PublicCupidScreen } from './PublicCupidScreen';
import { RankingScreen } from './RankingScreen';
import { ReputationCard } from './ReputationCard';
import { ReputationScreen } from './ReputationScreen';
import { entry, installFakeReputation, myReputation, type FakeReputation } from './testKit';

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

const signedIn = { status: 'signedIn', scope: { kind: 'account', accountId: 'acc-a' } } as const;

function setup(init: Partial<FakeReputation> = {}) {
  const api = createFakeApi();
  installFakeConnections(api, {
    matches: [{ id: 'm1', name: 'Lucía', status: 'active', celebrate: false }],
  });
  const server = installFakeReputation(api, init);
  // El perfil público lo sirve `/cupid/public` (Fase 11).
  installFakeRewards(api, { cupids: init.cupids ?? {} });
  return { api, server, repositories: createApiRepositories(api.transport) };
}
const show = (ui: React.ReactElement, s: ReturnType<typeof setup>) =>
  renderWithProviders(ui, { auth: signedIn, repositories: s.repositories, roles: ['cupid'] });
const demo = (ui: React.ReactElement) =>
  renderWithProviders(ui, { repositories: createMockRepositories({ latencyMs: 0 }) });
/** Sin porcentajes ni puntuaciones en ningún texto. */
const noScores = () => expect(screen.queryByText(/%|puntos|puntuación/i)).toBeNull();

// Deja que terminen las consultas pendientes (recompensas, «Descubrir») antes de desmontar.
afterEach(() => act(() => new Promise<void>((r) => setTimeout(r, 0))));

beforeEach(() => {
  mockPush.mockClear();
  mockReplace.mockClear();
});

describe('ReputationCard', () => {
  it('shows level, coarse progress, next goal, recent badges and links, without scores', async () => {
    await show(<ReputationCard />, setup());
    const card = await screen.findByTestId('reputation-card');
    expect(within(card).getByText('Cupido en prácticas')).toBeTruthy();
    expect(within(card).getByText('Tus recomendaciones están generando conexiones.')).toBeTruthy();
    expect(screen.getByTestId('reputation-goal')).toHaveTextContent(
      'Próximo objetivo: Conexiones (aceptación mutua) (1 de 3)',
    );
    expect(await within(card).findByText('Primera conexión')).toBeTruthy();
    const bar = within(card).getByRole('progressbar', {
      name: 'Avance hacia el siguiente nivel',
    });
    expect(bar.props['aria-valuenow']).toBe(55);
    expect(bar.props['aria-valuetext']).toBe('1 de 3 requisitos cumplidos');
    noScores();
    await fireEvent.press(screen.getByRole('button', { name: 'Mi reputación' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Insignias' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Clasificación' }));
    expect(mockPush.mock.calls.map((c) => c[0])).toEqual([
      '/reputation',
      '/reputation/badges',
      '/reputation/ranking',
    ]);
  });

  it('handles a brand new Cupid without history or badges', async () => {
    const s = setup({
      mine: myReputation({
        level: 1,
        message: 'getting_started',
        recentBadges: [],
        badgesEarned: 0,
        stats: { recommendations: 0, connections: 0, months: 0 },
      }),
    });
    await show(<ReputationCard />, s);
    expect(await screen.findByText('Nuevo Cupido')).toBeTruthy();
    expect(screen.getByText(/Tus primeras recomendaciones cuidadas/)).toBeTruthy();
    expect(s.api.calls.map((c) => c.path)).not.toContain('/cupid/badges');
  });

  it('says it is paused and hides the goal', async () => {
    await show(<ReputationCard />, setup({ mine: myReputation({ paused: true }) }));
    expect(await screen.findByText(/en pausa mientras tu cuenta/)).toBeTruthy();
    expect(screen.queryByTestId('reputation-goal')).toBeNull();
  });

  it('shows an error that can be retried', async () => {
    const s = setup();
    s.api.failNext('GET /cupid/reputation', new AuthError({ kind: 'network' }));
    await show(<ReputationCard />, s);
    await fireEvent.press(await screen.findByRole('button', { name: 'Cargar reputación' }));
    expect(await screen.findByTestId('reputation-card')).toBeTruthy();
  });

  it('is hidden without the Cupid role and in the demo', async () => {
    const s = setup();
    s.api.failNext('GET /cupid/reputation', apiError(403, 'cupid_role_required'));
    await show(<ReputationCard />, s);
    await waitFor(() => expect(screen.queryByText('Cargando tu reputación…')).toBeNull());
    expect(screen.queryByTestId('reputation-card')).toBeNull();
    expect(screen.queryByTestId('reputation-error')).toBeNull();
  });

  it('appears under the Cupid activity of the profile only for accounts', async () => {
    await show(<ProfileScreen />, setup());
    const activity = await screen.findByTestId('activity-section');
    expect(await within(activity).findByTestId('reputation-card')).toBeTruthy();
  });

  it('does not appear in the demo profile', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'] });
    await screen.findByTestId('activity-section');
    expect(screen.queryByTestId('reputation-card')).toBeNull();
    expect(screen.queryByText(/Mi reputación/)).toBeNull();
  });
});

describe('Mi reputación', () => {
  it('is the root of the «Ranking» tab: no back button and the own position stands out', async () => {
    const s = setup({
      mine: myReputation({
        ranking: {
          participating: true,
          eligible: true,
          missing: [],
          available: true,
          position: 3,
          positionDelta: 2,
        },
      }),
    });
    await show(<ReputationScreen inTab />, s);
    expect(await screen.findByTestId('ranking-position')).toHaveTextContent(
      /Tu posición3\.ºSube 2 puestos esta semana/,
    );
    expect(screen.getByRole('header', { name: 'Ranking' })).toBeTruthy();
    expect(screen.queryByTestId('reputation-back')).toBeNull();
    noScores();
  });

  it('keeps «Atrás» outside the tab and hides the position until there is one', async () => {
    await show(<ReputationScreen />, setup());
    await screen.findByTestId('reputation-summary');
    expect(screen.getByTestId('reputation-back')).toBeTruthy();
    expect(screen.queryByTestId('ranking-position')).toBeNull();
  });

  it('lists requirements (hidden ones only as met or pending) and the evolution', async () => {
    await show(<ReputationScreen />, setup());
    expect(await screen.findByText('Para llegar a Cupido destacado')).toBeTruthy();
    expect(screen.getByTestId('requirement-connections').props.accessibilityLabel).toBe(
      'Conexiones (aceptación mutua): 1 de 3. Pendiente',
    );
    expect(screen.getByTestId('requirement-quality').props.accessibilityLabel).toBe(
      'Calidad de tus recomendaciones: Pendiente. Pendiente',
    );
    expect(screen.getByText('Sello: Buena')).toBeTruthy();
    const chart = await screen.findByTestId('history-chart');
    expect(chart.props.accessibilityLabel).toBe(
      'Evolución de tu nivel. noviembre de 2026: Nuevo Cupido; diciembre de 2026: Cupido en prácticas',
    );
    expect(screen.getByTestId('how-it-works')).toBeTruthy();
    noScores();
  });

  it('explains an empty history', async () => {
    await show(<ReputationScreen />, setup({ history: { points: [], levelChanges: [] } }));
    expect(await screen.findByTestId('history-empty')).toBeTruthy();
  });

  it('joins and leaves the ranking only when the person toggles it', async () => {
    const s = setup();
    await show(<ReputationScreen />, s);
    const toggle = await screen.findByTestId('toggle-ranking');
    expect(toggle.props.accessibilityRole).toBe('switch');
    expect(toggle).not.toBeChecked();
    await fireEvent.press(toggle);
    await waitFor(() => expect(screen.getByTestId('toggle-ranking')).toBeChecked());
    expect(s.api.calls.find((c) => c.method === 'PUT')).toMatchObject({
      path: '/cupid/reputation/ranking-participation',
      body: { participate: true },
    });
    await fireEvent.press(screen.getByTestId('toggle-ranking'));
    await waitFor(() => expect(s.server.mine.ranking.participating).toBe(false));
  });

  it('says what is missing to appear and reports a failed change', async () => {
    const s = setup({
      mine: myReputation({
        ranking: {
          participating: true,
          eligible: false,
          missing: ['level', 'review'],
          available: true,
          position: null,
          positionDelta: null,
        },
      }),
    });
    await show(<ReputationScreen />, s);
    expect(await screen.findByTestId('ranking-note')).toHaveTextContent(
      'Aún no apareces. Falta: alcanzar el nivel mínimo; que termine una revisión de actividad.',
    );
    s.api.failNext('PUT /cupid/reputation', new AuthError({ kind: 'network' }));
    await fireEvent.press(screen.getByTestId('toggle-ranking'));
    expect(await screen.findByTestId('participation-error')).toBeTruthy();
  });

  it('keeps the main actions in the fixed footer, outside the scroll', async () => {
    await show(<ReputationScreen />, setup());
    await screen.findByTestId('reputation-summary');
    const scroll = screen.container.queryAll((n) => n.type === 'RCTScrollView')[0]!;
    expect(within(scroll).queryByTestId('open-ranking')).toBeNull();
    expect(screen.getByTestId('open-ranking')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('open-ranking'));
    expect(mockPush).toHaveBeenCalledWith('/reputation/ranking');
  });

  it('retries after a failed load', async () => {
    const s = setup();
    s.api.failNext('GET /cupid/reputation', new AuthError({ kind: 'network' }));
    await show(<ReputationScreen />, s);
    await fireEvent.press(await screen.findByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByTestId('reputation-summary')).toBeTruthy();
  });

  it('asks to activate Cupido on 403', async () => {
    const s = setup();
    s.api.failNext('GET /cupid/reputation', apiError(403, 'cupid_role_required'));
    await show(<ReputationScreen />, s);
    expect(await screen.findByText('Activa Cupido para ver esto')).toBeTruthy();
  });

  it('does not invent reputation in the demo', async () => {
    await demo(<ReputationScreen />);
    expect(await screen.findByText('La reputación es de las cuentas')).toBeTruthy();
  });
});

describe('Insignias', () => {
  it('groups by category, dates the earned ones and bars only visible progress', async () => {
    await show(<BadgesScreen />, setup());
    const earned = await screen.findByTestId('badge-first_connection');
    expect(within(earned).getByText('Conseguida el 10 de diciembre de 2026')).toBeTruthy();
    expect(within(screen.getByTestId('category-quality')).getByText('Cómo good_eye')).toBeTruthy();
    expect(within(screen.getByTestId('badge-good_eye')).queryByRole('progressbar')).toBeNull();
    const steady = within(screen.getByTestId('badge-steady')).getByRole('progressbar', {
      name: 'Avance de Constancia',
    });
    expect(steady.props['aria-valuenow']).toBe(34);
    noScores();
  });

  it('retries after an error', async () => {
    const s = setup();
    s.api.failNext('GET /cupid/badges', new AuthError({ kind: 'network' }));
    await show(<BadgesScreen />, s);
    await fireEvent.press(await screen.findByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByTestId('badge-first_connection')).toBeTruthy();
  });
});

describe('Clasificación', () => {
  const list = [
    entry(1, 'Ana', { featuredBadges: ['first_connection'], positionDelta: 2 }),
    entry(1, 'Beto', { positionDelta: -1 }),
    entry(3, 'Cris', { isNew: true }),
    entry(4, 'Dani'),
    entry(5, 'Yo', { isMe: true, positionDelta: 0 }),
  ];

  it('shows an honest message when there are not enough Cupids', async () => {
    await show(<RankingScreen />, setup({ available: false }));
    expect(
      await screen.findByText('Aún no hay suficientes Cupidos para una clasificación justa'),
    ).toBeTruthy();
    expect(screen.queryByTestId('ranking-me')).toBeNull();
    expect(screen.queryByTestId('ranking-more')).toBeNull();
  });

  it('shows shared positions, highlights the first three and paginates', async () => {
    const s = setup({ ranking: list });
    await show(<RankingScreen />, s);
    expect(await screen.findByTestId('ranking-top-h-Ana')).toBeTruthy();
    expect(screen.getByTestId('ranking-top-h-Beto')).toBeTruthy();
    expect(screen.queryByTestId('ranking-top-h-Dani')).toBeNull();
    expect(screen.getByText('Sube 2 puestos')).toBeTruthy();
    expect(screen.getByText('Baja 1 puesto')).toBeTruthy();
    expect(screen.getByText('Nuevo en la clasificación')).toBeTruthy();
    expect(await screen.findByText('Primera conexión')).toBeTruthy();
    // El lector de pantalla oye también la variación, «Nuevo» y las insignias.
    expect(screen.getByTestId('ranking-entry-h-Ana').props.accessibilityLabel).toMatch(
      /Sube 2 puestos, Insignias: Primera conexión$/,
    );
    expect(screen.getByTestId('ranking-entry-h-Cris').props.accessibilityLabel).toMatch(
      /Nuevo en la clasificación/,
    );
    // La posición propia queda fija aunque aún no se haya cargado la página donde está.
    expect(screen.getByTestId('ranking-me')).toHaveTextContent(/Tu posición: 5 de 5/);
    expect(screen.queryByTestId('ranking-entry-h-Yo')).toBeNull();
    await fireEvent.press(screen.getByTestId('ranking-more'));
    expect(await screen.findByTestId('ranking-entry-h-Yo')).toBeTruthy();
    expect(screen.getByText('Yo (tú)')).toBeTruthy();
    expect(s.api.calls.map((c) => c.path)).toContain('/cupid/ranking?cursor=4');
    expect(screen.queryByTestId('ranking-more')).toBeNull();
    noScores();
  });

  it('opens a public profile, from the list and from the fixed footer', async () => {
    await show(<RankingScreen />, setup({ ranking: list }));
    await fireEvent.press(await screen.findByTestId('ranking-entry-h-Ana'));
    await fireEvent.press(screen.getByTestId('ranking-me-open'));
    expect(mockPush.mock.calls.map((c) => c[0])).toEqual([
      '/reputation/cupid/h-Ana',
      '/reputation/cupid/h-Yo',
    ]);
  });

  it('retries the first load and a failed next page', async () => {
    const s = setup({ ranking: list });
    s.api.failNext('GET /cupid/ranking', new AuthError({ kind: 'network' }));
    await show(<RankingScreen />, s);
    await fireEvent.press(await screen.findByRole('button', { name: 'Reintentar' }));
    await screen.findByTestId('ranking-entry-h-Ana');
    s.api.failNext('GET /cupid/ranking?cursor', apiError(422, 'invalid_cursor'));
    await fireEvent.press(screen.getByTestId('ranking-more'));
    const failed = await screen.findByTestId('ranking-more-error');
    await fireEvent.press(within(failed).getByRole('button', { name: 'Reintentar' }));
    await waitFor(() => expect(screen.queryByTestId('ranking-more-error')).toBeNull());
  });

  it('refreshes on demand', async () => {
    const s = setup({ ranking: list });
    await show(<RankingScreen />, s);
    await screen.findByTestId('ranking-entry-h-Ana');
    s.server.ranking = [entry(1, 'Nora')];
    await fireEvent.press(screen.getByRole('button', { name: 'Actualizar' }));
    expect(await screen.findByTestId('ranking-entry-h-Nora')).toBeTruthy();
  });
});

describe('Perfil público', () => {
  const cupid = {
    handle: 'h-Ana',
    firstName: 'Ana',
    level: 5,
    tier: 'very_high',
    position: 2,
    badges: [{ id: 'first_connection', earnedAt: '2026-12-10T10:00:00.000Z' }],
    isMe: false,
  } as const;

  it('shows name, level, position and badges, never photos', async () => {
    await show(
      <PublicCupidScreen handle="h-Ana" />,
      setup({ cupids: { 'h-Ana': { ...cupid, badges: [...cupid.badges] } } }),
    );
    expect(await screen.findByText('Cupido de confianza')).toBeTruthy();
    expect(screen.getByText('Posición 2')).toBeTruthy();
    expect(await screen.findByTestId('public-badge-first_connection')).toBeTruthy();
    expect(screen.queryByRole('image')).toBeNull();
    noScores();
  });

  it('treats an unknown or withdrawn handle the same way', async () => {
    await show(<PublicCupidScreen handle="nope" />, setup());
    expect(await screen.findByText('Este Cupido ya no aparece')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Ver la clasificación' }));
    expect(mockReplace).toHaveBeenCalledWith('/reputation/ranking');
  });
});

describe('Valoración de la recomendación', () => {
  const detail = () => <ConnectionDetailScreen id="m1" />;

  it('sends a private answer and lets the person change it', async () => {
    const s = setup();
    await show(detail(), s);
    expect(await screen.findByText('¿Te pareció una buena recomendación?')).toBeTruthy();
    expect(screen.getByText(/no afecta a la otra persona/)).toBeTruthy();
    const yes = screen.getByRole('radio', { name: 'Sí, tenía sentido' });
    expect(yes).not.toBeChecked();
    await fireEvent.press(yes);
    await waitFor(() => expect(s.server.feedback.m1).toBe('positive'));
    expect(await screen.findByText(/Guardado/)).toBeTruthy();
    await fireEvent.press(screen.getByRole('radio', { name: 'No mucho' }));
    await waitFor(() => expect(s.server.feedback.m1).toBe('negative'));
    await waitFor(() => expect(screen.getByTestId('feedback-negative')).toBeChecked());
  });

  it.each([
    [404, 'match_not_found'],
    [410, 'match_unavailable'],
  ])('is hidden on %i', async (status, code) => {
    const s = setup();
    s.api.failNext('GET /matches/m1/recommendation-feedback', apiError(status, code));
    await show(detail(), s);
    await screen.findByTestId('connection-detail');
    expect(screen.queryByTestId('recommendation-feedback')).toBeNull();
  });

  it('hides if saving finds the connection gone, and reports other failures', async () => {
    const s = setup();
    await show(detail(), s);
    await screen.findByTestId('recommendation-feedback');
    s.api.failNext('PUT /matches', new AuthError({ kind: 'network' }));
    await fireEvent.press(screen.getByTestId('feedback-positive'));
    expect(await screen.findByTestId('feedback-error')).toBeTruthy();
    s.api.failNext('PUT /matches', apiError(410, 'match_unavailable'));
    await fireEvent.press(screen.getByTestId('feedback-positive'));
    await waitFor(() => expect(screen.queryByTestId('recommendation-feedback')).toBeNull());
  });
});
