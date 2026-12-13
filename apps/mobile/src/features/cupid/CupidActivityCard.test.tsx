import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import { createApiRepositories } from '@/data/api';
import { createMockRepositories } from '@/data/mock';
import { ProfileScreen } from '@/features/profile/ProfileScreen';
import { apiError, createFakeApi, type FakeApi } from '@/test/fakeApi';
import { renderWithProviders } from '@/test/utils';

import { dayLabel } from './CupidActivityCard';

jest.mock('expo-router', () => ({
  useRouter: () => ({ replace: jest.fn(), push: jest.fn() }),
}));

const ACCOUNT = { kind: 'account', accountId: 'acc-a' } as const;
const signedIn = { status: 'signedIn', scope: ACCOUNT } as const;

function seeded(decisions: ('fit' | 'no_fit')[]) {
  const api = createFakeApi();
  api.cupid.evaluations = decisions.map((decision, i) => ({
    operationId: `op-${i}`,
    assignmentId: `a${i}`,
    decision,
  }));
  return api;
}
const show = (api: FakeApi) =>
  renderWithProviders(<ProfileScreen />, {
    auth: signedIn,
    repositories: createApiRepositories(api.transport),
  });

describe('Mi actividad como Cupido', () => {
  it('in accounts shows the server counters, periods and the 14-day bars', async () => {
    const api = seeded(['fit', 'no_fit', 'fit']);
    await show(api);
    const card = await screen.findByTestId('cupid-activity');
    expect(within(card).getByLabelText('Parejas evaluadas: 3')).toBeTruthy();
    expect(within(card).getByLabelText('Flechazos: 2')).toBeTruthy();
    expect(within(card).getByLabelText('No encajan: 1')).toBeTruthy();
    for (const label of ['Hoy', 'Últimos 7 días', 'Últimos 30 días', 'Últimos 14 días']) {
      expect(within(card).getByText(label)).toBeTruthy();
    }
    expect(within(card).getAllByText('3 evaluadas · 2 flechazos').length).toBe(3);
    expect(within(card).getByTestId('activity-bars')).toBeTruthy();
    expect(api.calls.filter((c) => c.path === '/cupid/activity')).toHaveLength(1);
  });

  it('is not local: no «En este dispositivo» in accounts and nothing from the device ledger', async () => {
    const api = seeded(['fit']);
    await renderWithProviders(<ProfileScreen />, {
      auth: signedIn,
      repositories: createApiRepositories(api.transport),
      activity: { verdicts: { x: 'fit', y: 'fit', z: 'fit' } },
    });
    const section = await screen.findByTestId('activity-section');
    await within(section).findByTestId('cupid-activity');
    expect(within(section).queryByText('En este dispositivo')).toBeNull();
    expect(within(section).getByLabelText('Parejas evaluadas: 1')).toBeTruthy();
  });

  it('has no matches, hits, rankings or reputation, and keeps the community placeholder', async () => {
    await show(seeded(['fit']));
    const card = await screen.findByTestId('cupid-activity');
    expect(
      within(card).getByText(
        'Cuando haya parejas que se conozcan gracias a la comunidad, lo verás aquí.',
      ),
    ).toBeTruthy();
    expect(
      within(card).queryByText(/match|unidas|acierto|ranking|reputaci|puntos|nivel/i),
    ).toBeNull();
  });

  it('shows an error with Reintentar and recovers; never the local numbers', async () => {
    const api = seeded(['no_fit']);
    api.failNext('GET /cupid/activity', apiError(500, 'unknown'));
    await show(api);
    expect(await screen.findByTestId('activity-error')).toBeTruthy();
    expect(screen.queryByLabelText(/Parejas evaluadas/)).toBeNull();
    const section = screen.getByTestId('activity-section');
    fireEvent.press(within(section).getByRole('button', { name: 'Reintentar' }));
    expect(await within(section).findByLabelText('Parejas evaluadas: 1')).toBeTruthy();
  });

  it('shows a loading state before the server answers', async () => {
    const api = seeded(['fit']);
    const gate = api.hold('GET /cupid/activity');
    await show(api);
    expect(await screen.findByText('Cargando tu actividad…')).toBeTruthy();
    gate.release();
    await waitFor(() => expect(screen.queryByText('Cargando tu actividad…')).toBeNull());
  });

  it('the demo keeps its local counters, labelled, with no request to the API', async () => {
    await renderWithProviders(<ProfileScreen />, {
      roles: ['cupid'],
      repositories: createMockRepositories({ latencyMs: 0 }),
      activity: { verdicts: { a: 'fit', b: 'no_fit' } },
    });
    const section = await screen.findByTestId('activity-section');
    expect(within(section).getByLabelText('Parejas evaluadas: 2')).toBeTruthy();
    expect(within(section).getByLabelText('Flechazos enviados: 1')).toBeTruthy();
    expect(within(section).getByText('En este dispositivo')).toBeTruthy();
    expect(within(section).queryByTestId('cupid-activity')).toBeNull();
  });

  it('formats day labels from the server day without time zones', () => {
    expect(dayLabel('2026-12-09')).toBe('9 dic');
    expect(dayLabel('2026-01-31')).toBe('31 ene');
    expect(dayLabel('mal')).toBe('mal');
  });
});
