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
import AsyncStorage from '@react-native-async-storage/async-storage';

import { BadgesScreen } from './BadgesScreen';
import { PublicCupidScreen } from './PublicCupidScreen';
import { RankingScreen } from './RankingScreen';
import { ReputationCard } from './ReputationCard';
import { SEEN_KEY } from './recognitions';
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

describe('Logros', () => {
  const ranked = (over: Partial<ReturnType<typeof myReputation>['ranking']> = {}) =>
    myReputation({
      level: 3,
      progress: {
        fraction: 0.5,
        nextLevel: 4,
        requirements: [
          { id: 'recommendations', current: 20, target: 15, met: true },
          { id: 'connections', current: 6, target: 6, met: true },
          { id: 'months', current: 1, target: 2, met: false },
          { id: 'quality', met: false },
        ],
      },
      ranking: {
        participating: true,
        eligible: true,
        missing: [],
        available: true,
        position: 1,
        positionDelta: 2,
        ...over,
      },
    });

  it('is the root of the «Logros» tab: medallion, goal and the four blocks, without scores', async () => {
    await show(<ReputationScreen inTab />, setup());
    const hero = await screen.findByTestId('reputation-summary');
    expect(screen.getByRole('header', { name: 'Logros' })).toBeTruthy();
    expect(screen.queryByTestId('reputation-back')).toBeNull();
    expect(within(hero).getByText('Cupido en prácticas')).toBeTruthy();
    expect(within(hero).getByText('Nivel 2 de 6')).toBeTruthy();
    expect(screen.getByTestId('reputation-message')).toHaveTextContent(
      '1 conexión ha nacido de tus recomendaciones.',
    );
    const ring = screen.getByRole('progressbar', { name: 'Avance hacia el siguiente nivel' });
    expect(ring.props['aria-valuenow']).toBe(55);
    expect(ring.props['aria-valuetext']).toBe('1 de 3 requisitos cumplidos para Cupido destacado');
    // Solo lo que falta (los requisitos sin cifras, como pendientes) y cuántos ya se cumplen.
    expect(screen.getByTestId('reputation-goal')).toHaveTextContent(
      /^Para ser Cupido destacado te falta:/,
    );
    expect(screen.getByTestId('requirement-connections').props.accessibilityLabel).toBe(
      'Conexiones (aceptación mutua): 1 de 3',
    );
    expect(screen.getByTestId('requirement-quality').props.accessibilityLabel).toBe(
      'Acierto de tus recomendaciones: Pendiente',
    );
    expect(screen.queryByTestId('requirement-recommendations')).toBeNull();
    expect(screen.getByTestId('requirements-met')).toHaveTextContent('1 requisito ya cumplido');
    expect(screen.getByTestId('reputation-tip')).toHaveTextContent(/«No encajan» nunca te resta/);
    for (const id of ['open-rewards', 'open-badges', 'ranking-summary', 'open-how-it-works']) {
      expect(screen.getByTestId(id)).toBeTruthy();
    }
    // Sin «Sello», tendencia, gráfica ni «Descubrir» en la pantalla principal.
    expect(screen.queryByText(/Sello|Tendencia/)).toBeNull();
    expect(screen.queryByTestId('history-chart')).toBeNull();
    expect(screen.queryByTestId('discover-cupids')).toBeNull();
    noScores();
  });

  it('shows the path and the badge shelf: last earned and the next one', async () => {
    await show(<ReputationScreen />, setup());
    const path = await screen.findByTestId('open-rewards');
    expect(path.props.accessibilityLabel).toBe(
      'Tu camino: nivel 2 de 6. Ver niveles y recompensas',
    );
    const shelf = await screen.findByTestId('badge-shelf');
    expect(within(shelf).getByText('Primera conexión')).toBeTruthy();
    expect(within(shelf).getByText('Siguiente: Constancia')).toBeTruthy();
    expect(
      within(shelf).getAllByTestId('medal-earned', { includeHiddenElements: true }),
    ).toHaveLength(1);
    expect(
      within(shelf).getAllByTestId('medal-next', { includeHiddenElements: true }),
    ).toHaveLength(1);
    await fireEvent.press(screen.getByTestId('open-badges'));
    await fireEvent.press(path);
    expect(mockPush.mock.calls.map((c) => c[0])).toEqual(['/reputation/badges', '/rewards']);
  });

  it('keeps «Atrás» outside the tab', async () => {
    await show(<ReputationScreen />, setup());
    await screen.findByTestId('reputation-summary');
    expect(screen.getByTestId('reputation-back')).toBeTruthy();
  });

  it('shows the own position, who shares it and only rises', async () => {
    const s = setup({
      mine: ranked(),
      ranking: [
        entry(1, 'Nuria', { isMe: true }),
        entry(1, 'Álvaro'),
        entry(1, 'Pablo'),
        entry(4, 'Elena'),
      ],
    });
    await show(<ReputationScreen inTab />, s);
    const card = await screen.findByTestId('ranking-position');
    expect(card).toHaveTextContent(/1\.º/);
    expect(await screen.findByTestId('ranking-shared')).toHaveTextContent(
      'Compartido con Álvaro y Pablo',
    );
    expect(screen.getByTestId('ranking-rise')).toHaveTextContent('Subes 2 puestos esta semana');
    await fireEvent.press(card);
    expect(mockPush).toHaveBeenCalledWith('/reputation/ranking');
    await screen.unmount();
    await show(<ReputationScreen inTab />, setup({ mine: ranked({ positionDelta: -3 }) }));
    await screen.findByTestId('ranking-position');
    expect(screen.queryByTestId('ranking-rise')).toBeNull();
    expect(screen.queryByText(/Baja/)).toBeNull();
  });

  it('explains when the ranking unlocks, without a toggle on the screen', async () => {
    await show(
      <ReputationScreen />,
      setup({ mine: myReputation({ ranking: { ...myReputation().ranking, missing: ['level'] } }) }),
    );
    expect(await screen.findByTestId('ranking-note')).toHaveTextContent(
      'Se abre en el nivel 3 (Cupido destacado) con al menos 10 recomendaciones con resultado. Es voluntaria.',
    );
    expect(screen.queryByTestId('join-ranking')).toBeNull();
    expect(screen.queryByTestId('toggle-ranking')).toBeNull();
  });

  it('invites an eligible Cupid to join, and joins only on request', async () => {
    const s = setup({ mine: ranked({ participating: false, position: null }) });
    await show(<ReputationScreen />, s);
    await fireEvent.press(await screen.findByTestId('join-ranking'));
    await waitFor(() => expect(s.server.mine.ranking.participating).toBe(true));
    expect(s.api.calls.find((c) => c.method === 'PUT')).toMatchObject({
      path: '/cupid/reputation/ranking-participation',
      body: { participate: true },
    });
  });

  it('joins and leaves the ranking from the settings sheet', async () => {
    const s = setup();
    await show(<ReputationScreen />, s);
    await fireEvent.press(await screen.findByTestId('open-logros-settings'));
    const toggle = await screen.findByTestId('toggle-ranking');
    expect(toggle.props.accessibilityRole).toBe('switch');
    expect(toggle).not.toBeChecked();
    await fireEvent.press(toggle);
    await waitFor(() => expect(screen.getByTestId('toggle-ranking')).toBeChecked());
    await fireEvent.press(screen.getByTestId('toggle-ranking'));
    await waitFor(() => expect(s.server.mine.ranking.participating).toBe(false));
    await fireEvent.press(screen.getByTestId('open-reward-history'));
    expect(mockPush).toHaveBeenCalledWith('/rewards/history');
  });

  it('says what is missing to appear and reports a failed change', async () => {
    const s = setup({
      mine: myReputation({
        level: 3,
        ranking: {
          participating: true,
          eligible: false,
          missing: ['results', 'review'],
          available: true,
          position: null,
          positionDelta: null,
        },
      }),
    });
    await show(<ReputationScreen />, s);
    expect(await screen.findByTestId('ranking-note')).toHaveTextContent(
      'Aún no apareces. Falta: que más de tus recomendaciones tengan resultado; que termine una revisión de actividad.',
    );
    await fireEvent.press(screen.getByTestId('open-logros-settings'));
    s.api.failNext('PUT /cupid/reputation', new AuthError({ kind: 'network' }));
    await fireEvent.press(await screen.findByTestId('toggle-ranking'));
    expect(await screen.findByTestId('participation-error')).toBeTruthy();
  });

  it('explains how reputation is earned in a sheet', async () => {
    await show(<ReputationScreen />, setup());
    await fireEvent.press(await screen.findByTestId('open-how-it-works'));
    const sheet = await screen.findByTestId('how-it-works');
    expect(within(sheet).getByText('Importa más acertar que recomendar mucho.')).toBeTruthy();
    expect(within(sheet).getByText('6. Cupido referente')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('how-it-works-done'));
    await waitFor(() => expect(screen.queryByTestId('how-it-works')).toBeNull());
  });

  it('says it is paused, dims the medallion and hides the goal', async () => {
    await show(<ReputationScreen />, setup({ mine: myReputation({ paused: true }) }));
    expect(await screen.findByTestId('reputation-message')).toHaveTextContent(
      /en pausa mientras tu cuenta tenga una medida activa/,
    );
    expect(screen.queryByTestId('reputation-goal')).toBeNull();
  });

  it('celebrates the top level and has no next goal', async () => {
    await show(
      <ReputationScreen />,
      setup({
        mine: myReputation({
          level: 6,
          progress: { fraction: 1, nextLevel: null, requirements: [] },
        }),
      }),
    );
    expect(await screen.findByTestId('reputation-goal')).toHaveTextContent(
      'Has llegado al nivel más alto. Ahora cuenta mantener tus aciertos.',
    );
    expect(
      screen.getByRole('progressbar', { name: 'Avance hacia el siguiente nivel' }).props[
        'aria-valuetext'
      ],
    ).toBe('Has llegado al nivel más alto');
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

describe('Novedades de Logros', () => {
  const seen = (snapshot: object) => ({ [SEEN_KEY]: JSON.stringify(snapshot) });
  const showWith = (s: ReturnType<typeof setup>, storage?: Record<string, string>) =>
    renderWithProviders(<ReputationScreen inTab />, {
      auth: signedIn,
      repositories: s.repositories,
      roles: ['cupid'],
      storage,
    });

  it('celebrates nothing on the first visit and remembers what was seen', async () => {
    await showWith(setup());
    await screen.findByTestId('badge-shelf');
    expect(screen.queryByTestId('reward-celebration')).toBeNull();
    await waitFor(async () =>
      expect(
        JSON.parse((await AsyncStorage.getItem(`cupii.scope.acc-a.${SEEN_KEY}`)) ?? 'null'),
      ).toEqual({ level: 2, nextLevel: 3, badges: ['first_connection'], met: ['recommendations'] }),
    );
  });

  it('groups a level-up and a new badge in one celebration and saves them when closed', async () => {
    const s = setup();
    await showWith(s, seen({ level: 1, nextLevel: 2, badges: [], met: [] }));
    const card = await screen.findByTestId('reward-celebration');
    expect(within(card).getByText('¡Ya eres Cupido en prácticas!')).toBeTruthy();
    expect(within(card).getByText('2 novedades desde tu última visita')).toBeTruthy();
    expect(await within(card).findByText('Insignia «Primera conexión»')).toBeTruthy();
    await fireEvent.press(within(card).getByTestId('celebration-dismiss'));
    expect(screen.queryByTestId('reward-celebration')).toBeNull();
    await waitFor(async () =>
      expect(
        JSON.parse((await AsyncStorage.getItem(`cupii.scope.acc-a.${SEEN_KEY}`)) ?? 'null'),
      ).toMatchObject({ level: 2, badges: ['first_connection'] }),
    );
  });

  it('never announces a level going down', async () => {
    await showWith(
      setup(),
      seen({ level: 3, nextLevel: 4, badges: ['first_connection'], met: [] }),
    );
    await screen.findByTestId('badge-shelf');
    expect(screen.queryByTestId('reward-celebration')).toBeNull();
  });

  it('waits while the tab is not focused', async () => {
    const s = setup();
    await renderWithProviders(<ReputationScreen inTab active={false} />, {
      auth: signedIn,
      repositories: s.repositories,
      roles: ['cupid'],
      storage: seen({ level: 1, nextLevel: 2, badges: [], met: [] }),
    });
    await screen.findByTestId('reputation-summary');
    expect(screen.queryByTestId('reward-celebration')).toBeNull();
  });
});

describe('Insignias', () => {
  it('shows a grid by category: earned, the next one and locked, with details in a sheet', async () => {
    await show(<BadgesScreen />, setup());
    const earned = await screen.findByTestId('badge-first_connection');
    expect(earned.props.accessibilityLabel).toBe(
      'Primera conexión. Conseguida el 10 de diciembre de 2026',
    );
    expect(
      within(earned).getByTestId('medal-earned', { includeHiddenElements: true }),
    ).toBeTruthy();
    expect(screen.getByTestId('badge-steady').props.accessibilityLabel).toBe(
      'Constancia. Pendiente. La siguiente',
    );
    expect(
      within(screen.getByTestId('category-quality')).getByTestId('medal-locked', {
        includeHiddenElements: true,
      }),
    ).toBeTruthy();
    expect(screen.getByTestId('badges-count')).toHaveTextContent('Tienes 1 de 3.');
    await fireEvent.press(screen.getByTestId('badge-good_eye'));
    const sheet = await screen.findByTestId('badge-detail');
    expect(within(sheet).getByText('Cómo good_eye')).toBeTruthy();
    expect(within(sheet).queryByRole('progressbar')).toBeNull();
    await fireEvent.press(within(sheet).getByTestId('badge-detail-close'));
    await fireEvent.press(screen.getByTestId('badge-steady'));
    const steady = within(await screen.findByTestId('badge-detail')).getByRole('progressbar', {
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

  it('shows compact rows with shared positions, only rises, and paginates', async () => {
    const s = setup({ ranking: list });
    await show(<RankingScreen />, s);
    const ana = await screen.findByTestId('ranking-entry-h-Ana');
    expect(screen.getByText('Cupido experto · Sube 2')).toBeTruthy();
    expect(screen.queryByText(/Baja/)).toBeNull();
    expect(screen.getByText('Cupido experto · Nuevo')).toBeTruthy();
    expect(screen.queryByText(/Sello|Calidad:/)).toBeNull();
    // El lector de pantalla oye la posición compartida, la subida y las insignias.
    await waitFor(() =>
      expect(ana.props.accessibilityLabel).toBe(
        'Posición 1, compartida: Ana, Cupido experto, Sube 2, Insignias: Primera conexión',
      ),
    );
    expect(screen.getByTestId('ranking-entry-h-Cris').props.accessibilityLabel).toMatch(
      /^Posición 3: Cris, Cupido experto, Nuevo$/,
    );
    // La posición propia queda fija aunque aún no se haya cargado la página donde está.
    expect(screen.getByTestId('ranking-me')).toHaveTextContent(/Tu posición: 5\.º de 5/);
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
