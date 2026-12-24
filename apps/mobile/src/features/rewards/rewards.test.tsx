import { act, fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import { createApiRepositories, createApiRewardsRepository } from '@/data/api';
import { createMockRepositories } from '@/data/mock';
import { AuthError } from '@/domain/auth/types';
import { ScopeDisposedError } from '@/domain/profile';
import { PublicCupidScreen } from '@/features/reputation/PublicCupidScreen';
import { ReputationCard } from '@/features/reputation/ReputationCard';
import { ReputationScreen } from '@/features/reputation/ReputationScreen';
import { installFakeReputation } from '@/features/reputation/testKit';
import { apiError, createFakeApi } from '@/test/fakeApi';
import { renderWithProviders } from '@/test/utils';

import { RewardDetailScreen } from './RewardDetailScreen';
import { RewardHistoryScreen } from './RewardHistoryScreen';
import { RewardsScreen } from './RewardsScreen';
import { cupid, grant, installFakeRewards, overview, reward, type FakeRewards } from './testKit';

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

function setup(init: Partial<FakeRewards> = {}) {
  const api = createFakeApi();
  installFakeReputation(api);
  const server = installFakeRewards(api, init);
  return { api, server, repositories: createApiRepositories(api.transport) };
}
const show = (ui: React.ReactElement, s: ReturnType<typeof setup>) =>
  renderWithProviders(ui, { auth: signedIn, repositories: s.repositories, roles: ['cupid'] });
const demo = (ui: React.ReactElement) =>
  renderWithProviders(ui, { repositories: createMockRepositories({ latencyMs: 0 }) });
const noScores = () => expect(screen.queryByText(/%|puntos|puntuación/i)).toBeNull();

const frame = reward('featured_frame', {
  name: 'Marco de Cupido destacado',
  state: 'unlocked',
  requirements: [{ kind: 'min_level', level: 3, met: true }],
  current: grant('g1'),
});
const spotlight = reward('level_spotlight', {
  name: 'Cupido destacado del mes',
  category: 'visibility',
  kind: 'temporary',
  durationDays: 30,
  repeatable: true,
  state: 'active',
  current: grant('g2', {
    rewardId: 'level_spotlight',
    occurrence: 'level-3',
    state: 'active',
    startsAt: '2026-12-10T10:00:00Z',
    endsAt: '2027-01-09T10:00:00Z',
  }),
});

beforeEach(() => {
  mockPush.mockClear();
  mockReplace.mockClear();
});

describe('Centro de recompensas', () => {
  it('explains how rewards are earned when there are none, without pushing to vote more', async () => {
    await show(<RewardsScreen />, setup());
    expect(await screen.findByText('0 beneficios activos')).toBeTruthy();
    expect(screen.getByTestId('rewards-empty')).toHaveTextContent(/No hace falta recomendar más/);
    expect(screen.getByTestId('rewards-next')).toHaveTextContent(
      'Próxima: Marco de Cupido destacado. Te falta: Nivel «Cupido destacado» o superior.',
    );
    expect(screen.getByTestId('reward-featured_frame').props.accessibilityLabel).toBe(
      'Marco de Cupido destacado, Reconocimiento · Por conseguir, Condiciones de featured_frame',
    );
    expect(screen.queryByTestId('reward-celebration')).toBeNull();
    noScores();
  });

  it('groups active, earned, revoked and pending rewards with their context', async () => {
    await show(
      <RewardsScreen />,
      setup({
        data: overview({
          activeCount: 1,
          unlockedCount: 3,
          nextReward: null,
          items: [
            spotlight,
            frame,
            reward('trusted_seal', {
              state: 'inactive',
              requirements: [{ kind: 'min_level', level: 5, met: false }],
            }),
            reward('rising_spotlight', {
              state: 'expired',
              current: grant('g3', { endsAt: '2026-12-01T00:00:00Z' }),
            }),
            reward('sustained_quality', {
              state: 'revoked',
              current: grant('g4', { revokeReason: 'integrity_review' }),
            }),
            reward('next_one', { state: 'available' }),
          ],
        }),
      }),
    );
    const active = await screen.findByTestId('rewards-active');
    expect(within(active).getByText('Hasta el 9 de enero de 2027')).toBeTruthy();
    const earned = screen.getByTestId('rewards-earned');
    expect(
      within(earned).getByText('Vuelve si recuperas el nivel Cupido de confianza'),
    ).toBeTruthy();
    expect(within(earned).getByText('Terminó el 1 de diciembre de 2026')).toBeTruthy();
    expect(within(earned).getByTestId('reward-featured_frame')).toBeTruthy();
    expect(
      within(screen.getByTestId('rewards-revoked')).getByText(
        'Retirada tras una revisión de integridad',
      ),
    ).toBeTruthy();
    expect(
      within(screen.getByTestId('rewards-pending')).getByText(/Se activará en unos minutos/),
    ).toBeTruthy();
    expect(screen.getByText('1 beneficio activo')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('reward-featured_frame'));
    expect(mockPush).toHaveBeenCalledWith('/rewards/featured_frame');
  });

  it('says it is paused while the account has a measure', async () => {
    await show(<RewardsScreen />, setup({ data: overview({ paused: true }) }));
    expect(await screen.findByTestId('rewards-paused')).toHaveTextContent(
      /en pausa mientras tu cuenta tenga una medida activa/,
    );
    expect(screen.getByRole('alert')).toBeTruthy();
  });

  it('explains the hold after an integrity review without details (C-03)', async () => {
    await show(<RewardsScreen />, setup({ data: overview({ onHold: true, nextReward: null }) }));
    expect(await screen.findByTestId('rewards-on-hold')).toHaveTextContent(
      /no se desbloquean recompensas nuevas/,
    );
    expect(screen.queryByTestId('rewards-paused')).toBeNull();
    expect(screen.queryByText(/fraude/i)).toBeNull();
  });

  it('keeps «Historial» fixed in the footer', async () => {
    await show(<RewardsScreen />, setup());
    await screen.findByTestId('rewards-summary');
    const scroll = screen.container.queryAll((n) => n.type === 'RCTScrollView')[0]!;
    expect(within(scroll).queryByTestId('open-reward-history')).toBeNull();
    await fireEvent.press(screen.getByTestId('open-reward-history'));
    expect(mockPush).toHaveBeenCalledWith('/rewards/history');
  });

  it('shows the initial loading state', async () => {
    const s = setup();
    const held = s.api.hold('GET /cupid/rewards');
    await show(<RewardsScreen />, s);
    expect(await screen.findByLabelText('Cargando tus recompensas…')).toBeTruthy();
    await act(async () => held.release());
  });

  it('retries after a failed load and names a lost connection', async () => {
    const s = setup();
    s.api.failNext('GET /cupid/rewards', new AuthError({ kind: 'network' }));
    await show(<RewardsScreen />, s);
    expect(await screen.findByText(/no tienes conexión/)).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByTestId('rewards-summary')).toBeTruthy();
  });

  it('asks to activate Cupido on 403 and invents nothing in the demo', async () => {
    const s = setup();
    s.api.failNext('GET /cupid/rewards', apiError(403, 'cupid_role_required'));
    await show(<RewardsScreen />, s);
    expect(await screen.findByText('Activa Cupido para ver esto')).toBeTruthy();
    await screen.unmount();
    await demo(<RewardsScreen />);
    expect(await screen.findByText('Las recompensas son de las cuentas')).toBeTruthy();
  });

  it('turns «Aparecer en Descubrir Cupidos» on and off and reports a failure', async () => {
    const s = setup();
    await show(<RewardsScreen />, s);
    const toggle = await screen.findByTestId('toggle-spotlight');
    expect(toggle.props.accessibilityRole).toBe('switch');
    expect(toggle).not.toBeChecked();
    expect(screen.getByText(/nunca fotos ni cifras/)).toBeTruthy();
    await fireEvent.press(toggle);
    await waitFor(() => expect(screen.getByTestId('toggle-spotlight')).toBeChecked());
    expect(screen.getByTestId('spotlight-note')).toHaveTextContent(
      'Aún no puedes aparecer. Falta: tener una recompensa de visibilidad activa.',
    );
    expect(s.api.calls.find((c) => c.method === 'PUT')).toMatchObject({
      path: '/cupid/spotlight-participation',
      body: { participate: true },
    });
    s.api.failNext('PUT /cupid/spotlight', new AuthError({ kind: 'network' }));
    await fireEvent.press(screen.getByTestId('toggle-spotlight'));
    expect(await screen.findByTestId('spotlight-error')).toBeTruthy();
  });

  it('says when you are being shown', async () => {
    await show(
      <RewardsScreen />,
      setup({
        data: overview({
          spotlight: {
            participating: true,
            eligibleSections: ['featured'],
            featuredNow: 'featured',
            missing: [],
          },
        }),
      }),
    );
    expect(await screen.findByTestId('spotlight-note')).toHaveTextContent(
      'Ahora apareces en Cupidos destacados.',
    );
  });
});

describe('Celebración de desbloqueo', () => {
  const two = () =>
    overview({
      items: [frame, spotlight],
      activeCount: 1,
      unlockedCount: 2,
      celebrate: [grant('g1'), grant('g2', { rewardId: 'level_spotlight' })],
    });

  it('shows one at a time and marks each as seen', async () => {
    const s = setup({ data: two() });
    await show(<RewardsScreen />, s);
    expect(await screen.findByText('Has desbloqueado «Marco de Cupido destacado»')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Entendido' })).toBeTruthy();
    await fireEvent.press(screen.getByTestId('celebration-dismiss'));
    expect(await screen.findByText('Has desbloqueado «Cupido destacado del mes»')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('celebration-view'));
    expect(mockPush).toHaveBeenCalledWith('/rewards/level_spotlight');
    await waitFor(() => expect(s.server.seen).toEqual(['g1', 'g2']));
    expect(screen.queryByTestId('reward-celebration')).toBeNull();
  });

  it('does not come back this session when saving «seen» fails', async () => {
    const s = setup({ data: overview({ items: [frame], celebrate: [grant('g1')] }) });
    s.api.failNext('PUT /cupid/rewards/seen', new AuthError({ kind: 'network' }));
    await show(<RewardsScreen />, s);
    await fireEvent.press(await screen.findByTestId('celebration-dismiss'));
    expect(screen.queryByTestId('reward-celebration')).toBeNull();
    await screen.unmount();
    await show(<RewardsScreen />, s);
    await screen.findByTestId('rewards-summary');
    expect(screen.queryByTestId('reward-celebration')).toBeNull();
  });

  it('never appears on a screen that is not focused', async () => {
    const s = setup({ data: two() });
    await show(<RewardsScreen active={false} />, s);
    await screen.findByTestId('rewards-summary');
    expect(screen.queryByTestId('reward-celebration')).toBeNull();
  });

  it('also appears in the «Ranking» tab', async () => {
    await show(<ReputationScreen inTab />, setup({ data: two() }));
    expect(await screen.findByTestId('reward-celebration')).toBeTruthy();
  });
});

describe('Detalle de recompensa', () => {
  const detail = (id: string) => <RewardDetailScreen rewardId={id} />;

  it('shows benefit, conditions, rules, dates and previous grants', async () => {
    const s = setup({
      data: overview({ items: [spotlight] }),
      grants: [
        spotlight.current!,
        grant('old', {
          rewardId: 'level_spotlight',
          state: 'revoked',
          revokedAt: '2026-11-01T00:00:00Z',
          revokeReason: 'technical_error',
        }),
      ],
    });
    await show(detail('level_spotlight'), s);
    expect(await screen.findByText('Beneficio de level_spotlight')).toBeTruthy();
    expect(screen.getByText('Temporal: 30 días desde que la consigues')).toBeTruthy();
    expect(screen.getByText('Se puede repetir: una vez por cada nivel nuevo')).toBeTruthy();
    expect(screen.getByText('No se acumula')).toBeTruthy();
    expect(screen.getByLabelText('Nivel «Cupido destacado» o superior. Pendiente')).toBeTruthy();
    expect(
      within(screen.getByTestId('reward-current')).getByText(/Termina el 9 de enero/),
    ).toBeTruthy();
    const old = screen.getByTestId('reward-grant-old');
    expect(within(old).getByText('Retirada por un error técnico')).toBeTruthy();
    expect(within(old).getByText('Retirada el 1 de noviembre de 2026')).toBeTruthy();
    noScores();
  });

  it('names the required badge', async () => {
    await show(
      detail('rising_spotlight'),
      setup({
        data: overview({
          items: [
            reward('rising_spotlight', {
              requirements: [
                { kind: 'badge', badge: 'good_eye', met: true },
                { kind: 'max_level', level: 3, met: true },
              ],
            }),
          ],
        }),
      }),
    );
    expect(await screen.findByLabelText('Insignia «Buen ojo». Cumplido')).toBeTruthy();
    expect(
      screen.getByLabelText('No haber pasado del nivel «Cupido destacado». Cumplido'),
    ).toBeTruthy();
  });

  it('says an unknown reward does not exist', async () => {
    await show(detail('nope'), setup());
    expect(await screen.findByText('Esta recompensa no existe')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Ver recompensas' }));
    expect(mockReplace).toHaveBeenCalledWith('/rewards');
  });
});

describe('Historial', () => {
  const grants = ['a', 'b', 'c', 'd'].map((id) => grant(id, { seen: true }));

  it('paginates by cursor and retries a failed page', async () => {
    const s = setup({ grants, data: overview({ items: [frame] }) });
    await show(<RewardHistoryScreen />, s);
    expect(await screen.findByTestId('history-a')).toBeTruthy();
    expect(screen.queryByTestId('history-d')).toBeNull();
    expect(screen.getByTestId('history-a').props.accessibilityLabel).toMatch(
      /^Marco de Cupido destacado, Obtenida, Obtenida el 10 de diciembre de 2026/,
    );
    s.api.failNext('GET /cupid/rewards/history?cursor', apiError(422, 'invalid_cursor'));
    await fireEvent.press(screen.getByTestId('history-more'));
    const failed = await screen.findByTestId('history-more-error');
    await fireEvent.press(within(failed).getByRole('button', { name: 'Reintentar' }));
    await waitFor(() => expect(screen.queryByTestId('history-more-error')).toBeNull());
    await fireEvent.press(screen.getByTestId('history-more'));
    expect(await screen.findByTestId('history-d')).toBeTruthy();
    expect(s.api.calls.map((c) => c.path)).toContain('/cupid/rewards/history?cursor=3');
    await fireEvent.press(screen.getByTestId('history-d'));
    expect(mockPush).toHaveBeenCalledWith('/rewards/featured_frame');
  });

  it('explains an empty history', async () => {
    await show(<RewardHistoryScreen />, setup());
    expect(await screen.findByText('Todavía no hay historial')).toBeTruthy();
  });

  it('retries the first load', async () => {
    const s = setup({ grants });
    s.api.failNext('GET /cupid/rewards/history', apiError(500, 'x'));
    await show(<RewardHistoryScreen />, s);
    await fireEvent.press(await screen.findByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByTestId('history-a')).toBeTruthy();
  });
});

describe('Ranking: recompensas y Descubrir Cupidos', () => {
  const discover = {
    available: true,
    generatedAt: '2026-12-24T00:00:00Z',
    nextRefreshAt: '2026-12-24T06:00:00Z',
    sections: [
      {
        id: 'featured' as const,
        items: [
          cupid('Ana', {
            recognitions: ['public_frame', 'public_seal', 'public_ribbon'],
            featuredBadges: ['first_connection'],
          }),
        ],
      },
      { id: 'rising' as const, items: [cupid('Beto')] },
    ],
  };

  it('links to the rewards with the active count and lists discovered Cupids', async () => {
    await show(<ReputationScreen inTab />, setup({ discover, data: overview({ activeCount: 2 }) }));
    const link = await screen.findByRole('button', {
      name: 'Recompensas · 2 beneficios activos',
    });
    await fireEvent.press(link);
    const featured = await screen.findByTestId('discover-section-featured');
    expect(within(featured).getByText('Cupidos destacados')).toBeTruthy();
    expect(within(featured).getByText('Destacado por su trayectoria')).toBeTruthy();
    expect(within(featured).getByTestId('frame')).toBeTruthy();
    expect(within(featured).getByText('De confianza')).toBeTruthy();
    expect(within(featured).getByText('Calidad sostenida')).toBeTruthy();
    expect(await within(featured).findByText('Primera conexión')).toBeTruthy();
    expect(screen.getByTestId('discover-h-Ana').props.accessibilityLabel).toBe(
      'Ana, Cupido destacado, Sello: Alta, Marco destacado, De confianza, Calidad sostenida, Insignias: Primera conexión',
    );
    expect(screen.getByText('Nuevos Cupidos con potencial')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('discover-h-Beto'));
    expect(mockPush.mock.calls.map((c) => c[0])).toEqual(['/rewards', '/reputation/cupid/h-Beto']);
    noScores();
  });

  it('hides the section when unavailable or failing', async () => {
    const s = setup();
    await show(<ReputationScreen />, s);
    await screen.findByTestId('open-rewards');
    expect(screen.queryByTestId('discover-cupids')).toBeNull();
    await screen.unmount();
    const failing = setup({ discover });
    failing.api.failNext('GET /cupid/discover', new AuthError({ kind: 'network' }));
    await show(<ReputationScreen />, failing);
    await screen.findByTestId('reputation-summary');
    expect(screen.queryByTestId('discover-cupids')).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('keeps a plain link when rewards fail to load', async () => {
    const s = setup();
    s.api.failNext('GET /cupid/rewards', apiError(500, 'x'));
    await show(<ReputationScreen />, s);
    expect(await screen.findByRole('button', { name: 'Recompensas' })).toBeTruthy();
  });

  it('adds the link to the profile card', async () => {
    await show(<ReputationCard />, setup({ data: overview({ activeCount: 1 }) }));
    const link = await screen.findByRole('button', { name: 'Recompensas, 1 beneficio activo' });
    await fireEvent.press(link);
    expect(mockPush).toHaveBeenCalledWith('/rewards');
  });

  it('shows nothing of rewards in the demo', async () => {
    await demo(<ReputationScreen />);
    await screen.findByText('La reputación es de las cuentas');
    expect(screen.queryByTestId('open-rewards')).toBeNull();
    expect(screen.queryByTestId('discover-cupids')).toBeNull();
  });
});

describe('Perfil público', () => {
  const base = {
    handle: 'h-Ana',
    firstName: 'Ana',
    level: 3 as const,
    tier: 'high' as const,
    badges: [],
    isMe: false,
  };

  it('has no position when only spotlighted, and shows marks and section', async () => {
    const s = setup({
      cupids: {
        'h-Ana': {
          ...base,
          position: null,
          recognitions: ['public_frame', 'public_seal'],
          spotlight: 'rising',
        },
      },
    });
    await show(<PublicCupidScreen handle="h-Ana" />, s);
    expect(await screen.findByTestId('public-spotlight')).toHaveTextContent(
      'Destacado en «Nuevos Cupidos con potencial»',
    );
    expect(screen.queryByText(/Posición/)).toBeNull();
    expect(screen.getByText('De confianza')).toBeTruthy();
    expect(screen.getByText('Marco de Cupido destacado')).toBeTruthy();
    expect(s.api.calls.map((c) => c.path)).toContain('/cupid/public/h-Ana');
  });

  it('treats a hidden or unknown handle the same way', async () => {
    await show(<PublicCupidScreen handle="nope" />, setup());
    expect(await screen.findByText('Este Cupido ya no aparece')).toBeTruthy();
  });
});

describe('Repositorio API de recompensas', () => {
  it('uses the routes and bodies of the contract', async () => {
    const api = createFakeApi();
    installFakeRewards(api, { data: overview({ items: [frame] }) });
    const repo = createApiRewardsRepository(api.transport);
    await repo.getRewards();
    await repo.getReward('featured_frame');
    await repo.getHistory();
    await repo.getHistory('a b');
    await repo.markSeen(['g1']);
    await repo.setSpotlightParticipation(true);
    await repo.discover();
    await expect(repo.getPublicCupid('x/y')).rejects.toMatchObject({ code: 'cupid_not_found' });
    await expect(repo.getReward('nope')).rejects.toMatchObject({ code: 'reward_not_found' });
    expect(api.calls.map((c) => `${c.method} ${c.path}`)).toEqual([
      'GET /cupid/rewards',
      'GET /cupid/rewards/featured_frame',
      'GET /cupid/rewards/history',
      'GET /cupid/rewards/history?cursor=a%20b',
      'PUT /cupid/rewards/seen',
      'PUT /cupid/spotlight-participation',
      'GET /cupid/discover',
      'GET /cupid/public/x%2Fy',
      'GET /cupid/rewards/nope',
    ]);
    expect(api.calls[4]!.body).toEqual({ grantIds: ['g1'] });
    expect(api.calls[5]!.body).toEqual({ participate: true });
  });

  it('does nothing after dispose', async () => {
    const api = createFakeApi();
    installFakeRewards(api);
    const repo = createApiRewardsRepository(api.transport);
    repo.dispose();
    await expect(repo.getRewards()).rejects.toBeInstanceOf(ScopeDisposedError);
    expect(api.calls).toHaveLength(0);
  });
});
